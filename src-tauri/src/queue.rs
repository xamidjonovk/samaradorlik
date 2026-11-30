//! SQLite-backed audio chunk queue — Tauri-managed state.
//!
//! Schema mirrors the IndexedDB queue in `frontend/src/lib/audioChunkQueue.ts`:
//!
//!   chunk_id    TEXT PRIMARY KEY   — UUID
//!   session_id  TEXT NOT NULL      — recording session UUID
//!   sequence    INTEGER NOT NULL   — monotonically increasing within session
//!   status      TEXT NOT NULL      — "pending" | "uploading" | "acked"
//!   retry_count INTEGER NOT NULL   — upload attempts so far
//!   checksum    TEXT NOT NULL      — SHA-256 hex of the blob bytes
//!   blob        BLOB NOT NULL      — raw audio bytes (Opus/WebM)
//!   created_at  INTEGER NOT NULL   — Unix ms timestamp
//!
//! The DB is stored at `<app-config-dir>/audio_chunk_queue.db` (unencrypted).
//! JS ↔ Rust blobs transfer as standard base64 strings.

use serde::{Deserialize, Serialize};
use sqlx::sqlite::{SqliteConnectOptions, SqlitePool, SqlitePoolOptions};
use sqlx::Row;
use std::str::FromStr;
use tauri::{AppHandle, Manager, State};

// ─── Managed state ────────────────────────────────────────────────────────────

/// Held in Tauri managed state; accessed by every queue command via State<>.
pub struct QueueDb(pub SqlitePool);

// ─── Public types ─────────────────────────────────────────────────────────────

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ChunkRecord {
    pub chunk_id: String,
    pub session_id: String,
    pub sequence: i64,
    pub status: String,
    pub retry_count: i64,
    pub checksum: String,
    /// Base64-encoded audio bytes (for JS ↔ Rust IPC)
    pub blob_b64: String,
    pub created_at: i64,
}

// ─── Init ────────────────────────────────────────────────────────────────────

/// Open (or create) the SQLite DB and run migrations.
/// Call this from `lib.rs` `setup()` before `.run()`.
pub async fn init(app: &AppHandle) -> Result<SqlitePool, String> {
    let config_dir = app
        .path()
        .app_config_dir()
        .map_err(|e| format!("app_config_dir error: {e}"))?;
    std::fs::create_dir_all(&config_dir)
        .map_err(|e| format!("create config dir error: {e}"))?;

    let db_path = config_dir.join("audio_chunk_queue.db");
    let db_url = format!("sqlite:{}", db_path.display());

    let opts = SqliteConnectOptions::from_str(&db_url)
        .map_err(|e| format!("sqlite options error: {e}"))?
        .create_if_missing(true);

    let pool = SqlitePoolOptions::new()
        .max_connections(4)
        .connect_with(opts)
        .await
        .map_err(|e| format!("sqlite connect error: {e}"))?;

    // Run migration inline — no external migration files needed
    sqlx::query(
        "CREATE TABLE IF NOT EXISTS chunks (
            chunk_id    TEXT    PRIMARY KEY,
            session_id  TEXT    NOT NULL,
            sequence    INTEGER NOT NULL,
            status      TEXT    NOT NULL DEFAULT 'pending',
            retry_count INTEGER NOT NULL DEFAULT 0,
            checksum    TEXT    NOT NULL,
            blob        BLOB    NOT NULL,
            created_at  INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_status      ON chunks (status);
        CREATE INDEX IF NOT EXISTS idx_session     ON chunks (session_id);
        CREATE INDEX IF NOT EXISTS idx_sess_status ON chunks (session_id, status);",
    )
    .execute(&pool)
    .await
    .map_err(|e| format!("migration error: {e}"))?;

    Ok(pool)
}

// ─── Tauri commands ───────────────────────────────────────────────────────────

/// Persist a new chunk to SQLite (idempotent via INSERT OR IGNORE).
/// `blob_b64` is a standard base64-encoded string of the raw audio bytes.
#[tauri::command]
pub async fn enqueue_chunk(
    db: State<'_, QueueDb>,
    chunk_id: String,
    session_id: String,
    sequence: i64,
    checksum: String,
    blob_b64: String,
    created_at: i64,
) -> Result<(), String> {
    let blob_bytes = b64_decode(&blob_b64)?;

    sqlx::query(
        "INSERT OR IGNORE INTO chunks
         (chunk_id, session_id, sequence, status, retry_count, checksum, blob, created_at)
         VALUES (?, ?, ?, 'pending', 0, ?, ?, ?)",
    )
    .bind(&chunk_id)
    .bind(&session_id)
    .bind(sequence)
    .bind(&checksum)
    .bind(&blob_bytes)
    .bind(created_at)
    .execute(&db.0)
    .await
    .map_err(|e| format!("enqueue_chunk error: {e}"))?;

    Ok(())
}

/// Return all chunks with status = "pending", ordered by created_at ASC.
/// Blob bytes are returned as base64 so they cross the Tauri IPC boundary.
#[tauri::command]
pub async fn get_pending_chunks(db: State<'_, QueueDb>) -> Result<Vec<ChunkRecord>, String> {
    let rows = sqlx::query(
        "SELECT chunk_id, session_id, sequence, status, retry_count, checksum, blob, created_at
         FROM chunks
         WHERE status = 'pending'
         ORDER BY created_at ASC",
    )
    .fetch_all(&db.0)
    .await
    .map_err(|e| format!("get_pending_chunks error: {e}"))?;

    let records = rows
        .into_iter()
        .map(|row| {
            let blob_bytes: Vec<u8> = row.get("blob");
            ChunkRecord {
                chunk_id: row.get("chunk_id"),
                session_id: row.get("session_id"),
                sequence: row.get("sequence"),
                status: row.get("status"),
                retry_count: row.get("retry_count"),
                checksum: row.get("checksum"),
                blob_b64: b64_encode(&blob_bytes),
                created_at: row.get("created_at"),
            }
        })
        .collect();

    Ok(records)
}

/// Delete a chunk from the queue (called after server ACK).
#[tauri::command]
pub async fn ack_chunk(db: State<'_, QueueDb>, chunk_id: String) -> Result<(), String> {
    sqlx::query("DELETE FROM chunks WHERE chunk_id = ?")
        .bind(&chunk_id)
        .execute(&db.0)
        .await
        .map_err(|e| format!("ack_chunk error: {e}"))?;

    Ok(())
}

/// Update status of a chunk (e.g. pending → uploading); optionally bump retry_count.
#[tauri::command]
pub async fn update_chunk_status(
    db: State<'_, QueueDb>,
    chunk_id: String,
    status: String,
    bump_retry: bool,
) -> Result<(), String> {
    if bump_retry {
        sqlx::query(
            "UPDATE chunks SET status = ?, retry_count = retry_count + 1 WHERE chunk_id = ?",
        )
        .bind(&status)
        .bind(&chunk_id)
        .execute(&db.0)
        .await
        .map_err(|e| format!("update_chunk_status error: {e}"))?;
    } else {
        sqlx::query("UPDATE chunks SET status = ? WHERE chunk_id = ?")
            .bind(&status)
            .bind(&chunk_id)
            .execute(&db.0)
            .await
            .map_err(|e| format!("update_chunk_status error: {e}"))?;
    }

    Ok(())
}

// ─── base64 helpers (no external dep) ────────────────────────────────────────

fn b64_encode(bytes: &[u8]) -> String {
    const ALPHA: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity((bytes.len() + 2) / 3 * 4);
    for chunk in bytes.chunks(3) {
        let b0 = chunk[0] as u32;
        let b1 = chunk.get(1).copied().unwrap_or(0) as u32;
        let b2 = chunk.get(2).copied().unwrap_or(0) as u32;
        let n = (b0 << 16) | (b1 << 8) | b2;
        out.push(ALPHA[((n >> 18) & 0x3F) as usize] as char);
        out.push(ALPHA[((n >> 12) & 0x3F) as usize] as char);
        out.push(if chunk.len() > 1 { ALPHA[((n >> 6) & 0x3F) as usize] as char } else { '=' });
        out.push(if chunk.len() > 2 { ALPHA[(n & 0x3F) as usize] as char } else { '=' });
    }
    out
}

fn b64_decode(s: &str) -> Result<Vec<u8>, String> {
    fn val(c: u8) -> Result<u32, String> {
        match c {
            b'A'..=b'Z' => Ok((c - b'A') as u32),
            b'a'..=b'z' => Ok((c - b'a' + 26) as u32),
            b'0'..=b'9' => Ok((c - b'0' + 52) as u32),
            b'+' => Ok(62),
            b'/' => Ok(63),
            b'=' => Ok(0),
            _ => Err(format!("invalid base64 char 0x{c:02x}")),
        }
    }
    let s = s.as_bytes();
    if s.len() % 4 != 0 {
        return Err("base64 length not multiple of 4".into());
    }
    let mut out = Vec::with_capacity(s.len() / 4 * 3);
    for chunk in s.chunks(4) {
        let n = (val(chunk[0])? << 18)
            | (val(chunk[1])? << 12)
            | (val(chunk[2])? << 6)
            | val(chunk[3])?;
        out.push(((n >> 16) & 0xFF) as u8);
        if chunk[2] != b'=' { out.push(((n >> 8) & 0xFF) as u8); }
        if chunk[3] != b'=' { out.push((n & 0xFF) as u8); }
    }
    Ok(out)
}
