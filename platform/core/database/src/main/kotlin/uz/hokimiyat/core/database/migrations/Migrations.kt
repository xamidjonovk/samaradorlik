package uz.hokimiyat.core.database.migrations

import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

/**
 * v1 → v2: add `active_flags` to `tasks` per TASK_FLOW.md §2.2. Existing
 * cached rows default to an empty JSON list — the next sync rewrites them
 * with the server's authoritative flag set.
 */
internal val MIGRATION_1_2: Migration = object : Migration(1, 2) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL(
            "ALTER TABLE tasks ADD COLUMN active_flags TEXT NOT NULL DEFAULT '[]'",
        )
    }
}

/**
 * v2 → v3: rewrite legacy TaskStatus wire strings to TASK_FLOW.md §2.1 canonical
 * values (projects-fsz). Cached rows from older app versions stored
 * `blocker`/`review`/`done`/`overdue`; without rewrite, [TaskStatus.fromWire]
 * returns null and the row decodes as the default state. The next sync rewrites
 * authoritatively — this just keeps offline reads valid until then.
 *
 * `overdue` collapses to `completed` per the issue spec: in the legacy schema,
 * `overdue` was used for past-deadline rows that had been marked done; the new
 * model derives overdue from deadline + status, so the closest legal terminal
 * is `completed`.
 */
internal val MIGRATION_2_3: Migration = object : Migration(2, 3) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL(
            """
            UPDATE tasks SET status = CASE status
                WHEN 'blocker' THEN 'blocked'
                WHEN 'review' THEN 'in_review'
                WHEN 'done' THEN 'completed'
                WHEN 'overdue' THEN 'completed'
                ELSE status
            END
            """.trimIndent(),
        )
    }
}

/**
 * v3 → v4: add `parent_task_id` to `tasks` per projects-rl1p (hierarchical
 * creator-chain). Nullable column — root tasks store NULL. The next sync
 * populates real values from the server.
 */
internal val MIGRATION_3_4: Migration = object : Migration(3, 4) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL("ALTER TABLE tasks ADD COLUMN parent_task_id TEXT DEFAULT NULL")
    }
}

/**
 * v4 → v5: add `comment_count` + `last_comment_at` to `tasks` per projects-raq5
 * so list rows can render a comment-count badge + unread dot without a
 * per-task round-trip. Existing rows default to zero / null; the next sync
 * overwrites with authoritative server values.
 */
internal val MIGRATION_4_5: Migration = object : Migration(4, 5) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL("ALTER TABLE tasks ADD COLUMN comment_count INTEGER NOT NULL DEFAULT 0")
        db.execSQL("ALTER TABLE tasks ADD COLUMN last_comment_at INTEGER DEFAULT NULL")
    }
}

/**
 * v5 → v6: add `cancelled_at` + `cancellation_reason` to `tasks` per
 * samaradorlik-a4g so the detail screen can render the cancellation reason
 * card + "Bekor qilindi" footer line (web TaskDrawer parity). Existing rows
 * default to null; the next sync overwrites with authoritative server values.
 */
internal val MIGRATION_5_6: Migration = object : Migration(5, 6) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL("ALTER TABLE tasks ADD COLUMN cancelled_at INTEGER DEFAULT NULL")
        db.execSQL("ALTER TABLE tasks ADD COLUMN cancellation_reason TEXT DEFAULT NULL")
    }
}

internal val ALL_MIGRATIONS: Array<Migration> = arrayOf(
    MIGRATION_1_2,
    MIGRATION_2_3,
    MIGRATION_3_4,
    MIGRATION_4_5,
    MIGRATION_5_6,
)
