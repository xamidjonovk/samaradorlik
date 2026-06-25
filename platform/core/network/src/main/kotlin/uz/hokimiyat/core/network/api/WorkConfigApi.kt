package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET
import retrofit2.http.Query

/**
 * Read-only org-wide working schedule.
 *
 * Mirrors `createCalendarApi.workConfig` in shared/src/api/index.ts. The
 * server resolves dept-level overrides when [departmentId] is provided and
 * returns the effective merged config — the client just stores the result.
 */
interface WorkConfigApi {

    @GET("calendar/work-config")
    suspend fun get(
        @Query("department_id") departmentId: String? = null,
    ): WorkConfigDto
}

@Serializable
data class WorkConfigDto(
    @SerialName("work_start_hour") val workStartHour: Int,
    @SerialName("work_end_hour") val workEndHour: Int,
    /** 0=Mon … 6=Sun. */
    @SerialName("work_days") val workDays: List<Int>,
    val timezone: String,
    @SerialName("updated_at") val updatedAt: String? = null,
)
