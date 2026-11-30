package uz.hokimiyat.core.database.entity

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import java.time.Instant

/**
 * Cached projection of `Task` from shared/src/types. Domain mapping happens
 * in the repository layer — entities stay close to backend wire shape so a
 * schema change is one Room migration rather than a domain refactor.
 */
@Entity(
    tableName = "tasks",
    indices = [
        Index("status"),
        Index("priority"),
        Index("department_id"),
        Index("deadline"),
        Index("creator_id"),
    ],
)
data class TaskEntity(
    @PrimaryKey
    val id: String,
    val title: String,
    val description: String?,
    val type: String,
    val priority: String,
    val status: String,
    @ColumnInfo(name = "creator_id") val creatorId: String,
    @ColumnInfo(name = "department_id") val departmentId: String?,
    val deadline: Instant?,
    val tags: List<String>,
    @ColumnInfo(name = "total_paused_minutes") val totalPausedMinutes: Int,
    @ColumnInfo(name = "overdue_reason") val overdueReason: String?,
    @ColumnInfo(name = "completed_at") val completedAt: Instant?,
    /**
     * samaradorlik-a4g: cancellation metadata. Both null unless status ==
     * cancelled. Added in DB migration v5 → v6; the next sync rewrites them
     * authoritatively.
     */
    @ColumnInfo(name = "cancelled_at", defaultValue = "NULL") val cancelledAt: Instant? = null,
    @ColumnInfo(name = "cancellation_reason", defaultValue = "NULL") val cancellationReason: String? = null,
    @ColumnInfo(name = "created_at") val createdAt: Instant,
    @ColumnInfo(name = "updated_at") val updatedAt: Instant,
    @ColumnInfo(name = "active_blocker_count") val activeBlockerCount: Int,
    /** TASK_FLOW.md §2.2 sub-state flags (delayed/blocked/escalated). JSON list. */
    @ColumnInfo(name = "active_flags", defaultValue = "[]") val activeFlags: List<String>,
    /**
     * projects-rl1p: hierarchical creator-chain. NULL → root task; non-null
     * means this row is a sub-task whose approval / cascade behaviour is
     * driven by the parent task.
     */
    @ColumnInfo(name = "parent_task_id", defaultValue = "NULL") val parentTaskId: String? = null,
    /**
     * projects-raq5: comment thread counters cached so the list row renders
     * the badge without a per-task round-trip. `lastCommentAt` is null when
     * no comments exist; sync rewrites both authoritatively.
     */
    @ColumnInfo(name = "comment_count", defaultValue = "0") val commentCount: Int = 0,
    @ColumnInfo(name = "last_comment_at", defaultValue = "NULL") val lastCommentAt: Instant? = null,
    /** Last sync timestamp — drives stale-while-revalidate in projects-yjc.12.2. */
    @ColumnInfo(name = "cached_at") val cachedAt: Instant,
)
