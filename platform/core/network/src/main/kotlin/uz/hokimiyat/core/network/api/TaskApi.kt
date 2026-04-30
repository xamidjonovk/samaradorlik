package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Read + status-mutation surface used by `TaskRepository`. Richer mutations
 * (create, blockers, deadline requests) live in dedicated APIs.
 */
interface TaskApi {

    /**
     * Backend now returns a paginated envelope (`{items, total, page, page_size}`)
     * — pre-pagination clients that decoded `List<TaskDto>` failed with
     * `Unexpected JSON token … expected start of array`. Mirrors
     * `NotificationListDto`.
     */
    @GET("tasks")
    suspend fun list(
        @Query("status") status: String? = null,
        @Query("department_id") departmentId: String? = null,
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = DEFAULT_PAGE_SIZE,
    ): TaskListDto

    @GET("tasks/{id}")
    suspend fun get(@Path("id") id: String): TaskDto

    /**
     * Drive the backend `STATUS_TRANSITIONS` gate. Server returns the freshly
     * persisted task — the repository upserts it so cache + UI converge in
     * one round trip. `overdue_reason` is required for transitions to or
     * from `overdue` (see `TaskTransitionsUseCase.needsReason`).
     */
    @POST("tasks/{id}/status")
    suspend fun updateStatus(
        @Path("id") id: String,
        @Body body: TaskStatusUpdateBody,
    ): TaskDto

    /**
     * Create a task. Server enforces creator role + the urgent-deadline
     * window; client gates the same constraints earlier (see
     * `feature:tasks` validators) so users get inline errors before round
     * trips. Returns the freshly persisted task with assignees populated.
     */
    @POST("tasks")
    suspend fun create(@Body body: TaskCreateBody): TaskDto

    companion object {
        const val DEFAULT_PAGE_SIZE: Int = 100
    }
}

/**
 * Wire shape for `GET /v1/tasks`. Server-side pagination envelope —
 * matches `NotificationListDto`. The list screen consumes [items] and
 * ignores the page metadata for now (P4.x stays single-page; pagination
 * lands later). Defaulted fields keep us forward-compatible with servers
 * that may rename or drop counters.
 */
@Serializable
data class TaskListDto(
    val items: List<TaskDto> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerialName("page_size") val pageSize: Int = 0,
)

@Serializable
data class TaskStatusUpdateBody(
    val status: String,
    @SerialName("overdue_reason") val overdueReason: String? = null,
)

/**
 * Wire shape for `POST /tasks`. Mirrors backend `TaskCreate` in
 * `backend/app/domains/tasks/schemas.py`. Optional fields are omitted with
 * `null` so the server applies its own defaults (e.g. business-day deadline,
 * single-assignee responsibility, empty tag list).
 */
@Serializable
data class TaskCreateBody(
    val title: String,
    val description: String? = null,
    val type: String = "simple",
    val priority: String = "medium",
    @SerialName("assignee_ids") val assigneeIds: List<String>,
    @SerialName("responsible_assignee_id") val responsibleAssigneeId: String? = null,
    @SerialName("department_id") val departmentId: String? = null,
    val deadline: String? = null,
    val tags: List<String> = emptyList(),
)

@Serializable
data class TaskDto(
    val id: String,
    val title: String,
    val description: String? = null,
    val type: String,
    val priority: String,
    val status: String,
    @SerialName("creator_id") val creatorId: String,
    @SerialName("department_id") val departmentId: String? = null,
    val deadline: String? = null,
    val tags: List<String> = emptyList(),
    @SerialName("total_paused_minutes") val totalPausedMinutes: Int = 0,
    @SerialName("overdue_reason") val overdueReason: String? = null,
    @SerialName("completed_at") val completedAt: String? = null,
    @SerialName("created_at") val createdAt: String,
    @SerialName("updated_at") val updatedAt: String,
    @SerialName("active_blocker_count") val activeBlockerCount: Int = 0,
    /** TASK_FLOW.md §2.2 sub-state flags surfaced from `task_flags` (resolved_at IS NULL). */
    @SerialName("active_flags") val activeFlags: List<String> = emptyList(),
    val assignees: List<TaskAssigneeDto> = emptyList(),
)

@Serializable
data class TaskAssigneeDto(
    @SerialName("user_id") val userId: String,
    @SerialName("full_name") val fullName: String,
    val email: String,
    @SerialName("is_responsible") val isResponsible: Boolean = false,
    val status: String,
    @SerialName("completed_at") val completedAt: String? = null,
    @SerialName("notification_outcome") val notificationOutcome: String? = null,
    @SerialName("notification_at") val notificationAt: String? = null,
    @SerialName("notification_skip_reason") val notificationSkipReason: String? = null,
)
