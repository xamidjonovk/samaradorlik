package uz.hokimiyat.core.database.entity

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import java.time.Instant

/**
 * data field is stored as a raw JSON string — backend's `Record<string, unknown>`
 * doesn't have a stable shape and feature:notifications decodes it on demand.
 */
@Entity(
    tableName = "notifications",
    indices = [Index("user_id"), Index("is_read"), Index("created_at")],
)
data class NotificationEntity(
    @PrimaryKey val id: String,
    @ColumnInfo(name = "user_id") val userId: String,
    val type: String,
    val title: String,
    val body: String,
    @ColumnInfo(name = "data_json") val dataJson: String?,
    @ColumnInfo(name = "is_read") val isRead: Boolean,
    @ColumnInfo(name = "read_at") val readAt: Instant?,
    @ColumnInfo(name = "created_at") val createdAt: Instant,
)
