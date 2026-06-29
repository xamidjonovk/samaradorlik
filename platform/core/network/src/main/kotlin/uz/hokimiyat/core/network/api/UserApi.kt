package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.MultipartBody
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.Query

/**
 * Read-only directory used by the task-create form to populate the assignee
 * picker (P4.4), plus self-service profile mutations (accounts stay admin-only).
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

    /** Current user's full profile (UserProfileOut; extra fields ignored). */
    @GET("users/me")
    suspend fun me(): AuthUser

    /** Self-edit own profile. Only provided (non-null) fields are applied. */
    @PATCH("users/me/profile")
    suspend fun updateProfile(@Body body: UpdateProfileRequest): AuthUser

    /** Upload own avatar. Multipart field name must be `file` (backend schema). */
    @Multipart
    @POST("users/me/avatar")
    suspend fun uploadAvatar(@Part file: MultipartBody.Part): AuthUser

    /**
     * Personal performance + standing within the user's department. Powers the
     * profile "Samaradorlik" tab; milestone badges are derived client-side from
     * the raw counts (nothing is persisted server-side).
     */
    @GET("users/me/performance")
    suspend fun performance(): PerformanceDto
}

/** One score delta in the performance timeline (oldest -> newest from server). */
@Serializable
data class ScoreHistoryItemDto(
    @SerialName("created_at") val createdAt: String,
    val delta: Int,
    val reason: String,
    @SerialName("score_after") val scoreAfter: Int,
)

/** GET users/me/performance — mirrors backend PerformanceOut. */
@Serializable
data class PerformanceDto(
    val score: Int,
    val level: Int = 9,
    @SerialName("total_tasks_assigned") val totalTasksAssigned: Int = 0,
    @SerialName("total_tasks_done") val totalTasksDone: Int = 0,
    @SerialName("total_tasks_overdue") val totalTasksOverdue: Int = 0,
    @SerialName("total_blockers_created") val totalBlockersCreated: Int = 0,
    @SerialName("completion_pct") val completionPct: Double = 0.0,
    @SerialName("department_id") val departmentId: String? = null,
    @SerialName("dept_size") val deptSize: Int = 0,
    @SerialName("dept_rank") val deptRank: Int? = null,
    @SerialName("dept_percentile") val deptPercentile: Double? = null,
    @SerialName("dept_avg_score") val deptAvgScore: Double = 0.0,
    @SerialName("dept_avg_completion_pct") val deptAvgCompletionPct: Double = 0.0,
    @SerialName("score_history") val scoreHistory: List<ScoreHistoryItemDto> = emptyList(),
)

/**
 * Self-service profile patch body. `explicitNulls = false` (NetworkJson) drops
 * null fields on encode, so unset fields are simply omitted from the request.
 */
@Serializable
data class UpdateProfileRequest(
    @SerialName("full_name") val fullName: String? = null,
    val phone: String? = null,
    val email: String? = null,
    @SerialName("birth_date") val birthDate: String? = null,
    val gender: String? = null,
    val telegram: String? = null,
    @SerialName("address_district_id") val addressDistrictId: String? = null,
    @SerialName("address_line") val addressLine: String? = null,
)

@Serializable
data class UserDto(
    val id: String,
    val email: String,
    @SerialName("full_name") val fullName: String,
    val role: String,
    @SerialName("department_id") val departmentId: String? = null,
    @SerialName("is_active") val isActive: Boolean = true,
)
