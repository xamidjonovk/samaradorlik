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

internal val ALL_MIGRATIONS: Array<Migration> = arrayOf(MIGRATION_1_2)
