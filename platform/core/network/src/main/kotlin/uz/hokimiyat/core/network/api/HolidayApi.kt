package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET
import retrofit2.http.Query

/**
 * Read-only holiday surface backing the calendar shading.
 *
 * Backend resolves dept-level overrides server-side and returns the merged
 * effective list — the client just passes the user's department id (or null
 * for the global set) and stores the response keyed by that scope.
 */
interface HolidayApi {

    @GET("calendar/holidays")
    suspend fun list(
        @Query("department_id") departmentId: String? = null,
    ): List<HolidayDto>
}

@Serializable
data class HolidayDto(
    val id: String,
    /** yyyy-MM-dd; recurring holidays carry an arbitrary year. */
    @SerialName("holiday_date") val holidayDate: String,
    val name: String,
    @SerialName("is_recurring") val isRecurring: Boolean = false,
)
