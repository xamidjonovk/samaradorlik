package uz.hokimiyat.core.database.entity

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.PrimaryKey
import java.time.Instant

/**
 * Singleton row — there's only one global WorkConfig at any time. Fixed
 * primary key keeps upserts trivial. Department-level overrides are
 * fetched on demand and not cached here (low cardinality, hits backend
 * each time).
 */
@Entity(tableName = "work_config")
data class WorkConfigEntity(
    @PrimaryKey val id: Int = SINGLETON_ID,
    @ColumnInfo(name = "work_start_hour") val workStartHour: Int,
    @ColumnInfo(name = "work_end_hour") val workEndHour: Int,
    /** 0=Mon .. 6=Sun. */
    @ColumnInfo(name = "work_days") val workDays: List<Int>,
    val timezone: String,
    @ColumnInfo(name = "updated_at") val updatedAt: Instant?,
) {
    companion object {
        const val SINGLETON_ID = 1
    }
}
