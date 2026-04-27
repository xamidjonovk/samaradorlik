package uz.hokimiyat.core.database.entity

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import java.time.Instant

/**
 * Per-task assignee row. Composite primary key (taskId, userId) — same user
 * can be on many tasks but only once per task.
 *
 * notification_outcome / notification_at / notification_skip_reason mirror
 * the backend's per-assignee FCM delivery state (NotificationSendOutcome).
 */
@Entity(
    tableName = "task_assignees",
    primaryKeys = ["task_id", "user_id"],
    foreignKeys = [
        ForeignKey(
            entity = TaskEntity::class,
            parentColumns = ["id"],
            childColumns = ["task_id"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
    indices = [Index("user_id"), Index("status")],
)
data class TaskAssigneeEntity(
    @ColumnInfo(name = "task_id") val taskId: String,
    @ColumnInfo(name = "user_id") val userId: String,
    @ColumnInfo(name = "full_name") val fullName: String,
    val email: String,
    @ColumnInfo(name = "is_responsible") val isResponsible: Boolean,
    val status: String,
    @ColumnInfo(name = "completed_at") val completedAt: Instant?,
    @ColumnInfo(name = "notification_outcome") val notificationOutcome: String?,
    @ColumnInfo(name = "notification_at") val notificationAt: Instant?,
    @ColumnInfo(name = "notification_skip_reason") val notificationSkipReason: String?,
)
