package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Read surface used by `TaskRepository`. Mutations (create / status transitions
 * / blockers) land in feature:tasks where the request shapes are richer.
 */
interface TaskApi {

    @GET("tasks")
    suspend fun list(
        @Query("status") status: String? = null,
        @Query("department_id") departmentId: String? = null,
    ): List<TaskDto>

    @GET("tasks/{id}")
    suspend fun get(@Path("id") id: String): TaskDto
}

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
