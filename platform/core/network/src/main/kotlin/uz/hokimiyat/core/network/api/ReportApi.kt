package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.ResponseBody
import retrofit2.http.GET
import retrofit2.http.Query
import retrofit2.http.Streaming

interface ReportApi {

    @GET("reports/summary")
    suspend fun summary(
        @Query("from") from: String,
        @Query("to") to: String,
        @Query("department_id") departmentId: String? = null,
    ): ReportSummaryDto

    /**
     * KPI payload (current window + year-over-year). Mirrors the web/mobile
     * `reportsApi.kpi` shape — same `/reports/kpi/export?format=json` route the
     * RN client hits, so the backend stays single-source.
     */
    @GET("reports/kpi/export")
    suspend fun kpi(
        @Query("from") from: String,
        @Query("to") to: String,
        @Query("department_id") departmentId: String? = null,
        @Query("format") format: String = "json",
    ): KpiPayloadDto

    /**
     * Streamed xlsx download. `@Streaming` keeps the body off the heap so
     * `ReportRepository.downloadXlsx` can copy straight to cacheDir.
     */
    @Streaming
    @GET("reports/kpi/export")
    suspend fun exportXlsx(
        @Query("from") from: String,
        @Query("to") to: String,
        @Query("department_id") departmentId: String? = null,
        @Query("format") format: String = "xlsx",
    ): ResponseBody
}

@Serializable
data class ReportSummaryDto(
    @SerialName("total_tasks") val totalTasks: Int,
    @SerialName("completed_tasks") val completedTasks: Int,
    @SerialName("overdue_tasks") val overdueTasks: Int,
    @SerialName("in_progress_tasks") val inProgressTasks: Int,
    @SerialName("avg_completion_minutes") val avgCompletionMinutes: Int = 0,
    @SerialName("by_department") val byDepartment: List<DepartmentReportDto> = emptyList(),
)

@Serializable
data class DepartmentReportDto(
    @SerialName("department_id") val departmentId: String,
    val name: String,
    val total: Int,
    val completed: Int,
    val overdue: Int,
)

@Serializable
data class KpiPayloadDto(
    val from: String,
    val to: String,
    val current: List<KpiRowDto> = emptyList(),
    val yoy: List<KpiRowDto> = emptyList(),
)

@Serializable
data class KpiRowDto(
    @SerialName("user_id") val userId: String,
    @SerialName("full_name") val fullName: String,
    val email: String,
    @SerialName("department_id") val departmentId: String? = null,
    val assigned: Int,
    val done: Int,
    @SerialName("completion_pct") val completionPct: Double,
    @SerialName("avg_delay_hours") val avgDelayHours: Double,
    val blockers: Int,
    @SerialName("blocker_freq") val blockerFreq: Double,
    val score: Double,
)
