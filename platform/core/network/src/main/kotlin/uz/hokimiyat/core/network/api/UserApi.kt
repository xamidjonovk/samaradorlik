package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET
import retrofit2.http.Query

/**
 * Read-only directory used by the task-create form to populate the assignee
 * picker (P4.4). Mutations live in admin flows we have not ported yet.
 */
interface UserApi {

    @GET("users")
    suspend fun list(
        @Query("is_active") isActive: Boolean? = null,
        @Query("department_id") departmentId: String? = null,
        @Query("role") role: String? = null,
        @Query("search") search: String? = null,
    ): List<UserDto>

    /**
     * projects-o9i1: users the current user may put on a new task's assignee
     * list, gated by the admin task-flow policy (department-head scoping,
     * level band, creator exclusion). Backend re-validates on task create.
     */
    @GET("task-flow/assignable-users")
    suspend fun assignableUsers(): List<UserDto>
}

@Serializable
data class UserDto(
    val id: String,
    val email: String,
    @SerialName("full_name") val fullName: String,
    val role: String,
    @SerialName("department_id") val departmentId: String? = null,
    @SerialName("is_active") val isActive: Boolean = true,
)
