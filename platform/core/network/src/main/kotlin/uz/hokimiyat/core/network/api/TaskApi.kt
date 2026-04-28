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

    @GET("tasks")
    suspend fun list(
        @Query("status") status: String? = null,
        @Query("department_id") departmentId: String? = null,
    ): List<TaskDto>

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
}

@Serializable
data class TaskStatusUpdateBody(
    val status: String,
    @SerialName("overdue_reason") val overdueReason: String? = null,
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
