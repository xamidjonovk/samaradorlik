/**
 * AudioChunkQueue — persistent local storage for audio chunks in the browser.
 *
 * Uses IndexedDB so chunks survive network drops, tab closes, and browser
 * crashes. A chunk is removed from the queue only after the server ACKs it.
 *
 * Schema per record:
 *   session_id   — recording session UUID
 *   chunk_id     — unique UUID per chunk
 *   sequence     — monotonically increasing integer within the session
 *   status       — "pending" | "uploading" | "acked"
 *   retry_count  — how many upload attempts have been made
 *   checksum     — SHA-256 hex of the blob bytes
 *   blob         — the raw audio Blob (Opus/WebM)
 *   created_at   — timestamp for ordering / debugging
 */

const DB_NAME = "audio_chunk_queue";
const DB_VERSION = 1;
const STORE = "chunks";

export type ChunkStatus = "pending" | "uploading" | "acked";

export interface AudioChunkRecord {
  chunk_id: string;
  session_id: string;
  sequence: number;
  status: ChunkStatus;
  retry_count: number;
  checksum: string;
  blob: Blob;
  created_at: number;
}

// ─── internal helpers ─────────────────────────────────────────────────────────

function openDB(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);

    req.onupgradeneeded = (event) => {
      const db = (event.target as IDBOpenDBRequest).result;
      if (!db.objectStoreNames.contains(STORE)) {
        const store = db.createObjectStore(STORE, { keyPath: "chunk_id" });
        store.createIndex("by_session", "session_id", { unique: false });
        store.createIndex("by_status", "status", { unique: false });
        store.createIndex("by_session_status", ["session_id", "status"], {
          unique: false,
        });
      }
    };

    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function computeChecksum(blob: Blob): Promise<string> {
  return blob.arrayBuffer().then((buf) =>
    crypto.subtle.digest("SHA-256", buf).then((hash) =>
      Array.from(new Uint8Array(hash))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("")
    )
  );
}

function generateUUID(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  // fallback for older environments
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

// ─── public API ───────────────────────────────────────────────────────────────

/**
 * Enqueue a raw audio Blob for a given session.
 * The checksum is computed automatically.
 * Returns the persisted record.
 */
export async function enqueue(
  sessionId: string,
  sequence: number,
  blob: Blob
): Promise<AudioChunkRecord> {
  const checksum = await computeChecksum(blob);
  const record: AudioChunkRecord = {
    chunk_id: generateUUID(),
    session_id: sessionId,
    sequence,
    status: "pending",
    retry_count: 0,
    checksum,
    blob,
    created_at: Date.now(),
  };

  const db = await openDB();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).put(record);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();

  return record;
}

/**
 * Mark a chunk as "acked" and delete it from the queue.
 * This is the ONLY place chunks are removed — always after server ACK.
 */
export async function markAcked(chunkId: string): Promise<void> {
  const db = await openDB();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    const store = tx.objectStore(STORE);
    const getReq = store.get(chunkId);
    getReq.onsuccess = () => {
      const record: AudioChunkRecord | undefined = getReq.result;
      if (record) {
        store.delete(chunkId);
      }
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

/**
 * Update the status of a chunk (e.g. pending → uploading).
 * Also bumps retry_count when moving back to pending after a failed attempt.
 */
export async function updateStatus(
  chunkId: string,
  status: ChunkStatus,
  bumpRetry = false
): Promise<void> {
  const db = await openDB();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    const store = tx.objectStore(STORE);
    const getReq = store.get(chunkId);
    getReq.onsuccess = () => {
      const record: AudioChunkRecord | undefined = getReq.result;
      if (record) {
        record.status = status;
        if (bumpRetry) record.retry_count += 1;
        store.put(record);
      }
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

/**
 * Return all chunks with status "pending" across all sessions,
 * ordered by created_at ascending (oldest first).
 */
export async function getPending(): Promise<AudioChunkRecord[]> {
  const db = await openDB();
  const records = await new Promise<AudioChunkRecord[]>((resolve, reject) => {
    const tx = db.transaction(STORE, "readonly");
    const idx = tx.objectStore(STORE).index("by_status");
    const req = idx.getAll(IDBKeyRange.only("pending"));
    req.onsuccess = () => resolve(req.result as AudioChunkRecord[]);
    req.onerror = () => reject(req.error);
  });
  db.close();
  return records.sort((a, b) => a.created_at - b.created_at);
}

/**
 * Return all chunks (any status) for a specific session,
 * ordered by sequence ascending.
 */
export async function getBySession(
  sessionId: string
): Promise<AudioChunkRecord[]> {
  const db = await openDB();
  const records = await new Promise<AudioChunkRecord[]>((resolve, reject) => {
    const tx = db.transaction(STORE, "readonly");
    const idx = tx.objectStore(STORE).index("by_session");
    const req = idx.getAll(IDBKeyRange.only(sessionId));
    req.onsuccess = () => resolve(req.result as AudioChunkRecord[]);
    req.onerror = () => reject(req.error);
  });
  db.close();
  return records.sort((a, b) => a.sequence - b.sequence);
}

/**
 * Delete all chunks for a session regardless of status.
 * Call this after the session has been fully confirmed on the server.
 */
export async function clearSession(sessionId: string): Promise<void> {
  const chunks = await getBySession(sessionId);
  if (chunks.length === 0) return;

  const db = await openDB();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    const store = tx.objectStore(STORE);
    for (const chunk of chunks) {
      store.delete(chunk.chunk_id);
    }
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

/**
 * Return every record in the queue (for debugging / admin views).
 */
export async function getAll(): Promise<AudioChunkRecord[]> {
  const db = await openDB();
  const records = await new Promise<AudioChunkRecord[]>((resolve, reject) => {
    const tx = db.transaction(STORE, "readonly");
    const req = tx.objectStore(STORE).getAll();
    req.onsuccess = () => resolve(req.result as AudioChunkRecord[]);
    req.onerror = () => reject(req.error);
  });
  db.close();
  return records.sort((a, b) => a.created_at - b.created_at);
}

/**
 * Drop and recreate the entire IndexedDB store.
 * Useful for development / test teardown only.
 */
export function destroyDB(): Promise<void> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.deleteDatabase(DB_NAME);
    req.onsuccess = () => resolve();
    req.onerror = () => reject(req.error);
  });
}
