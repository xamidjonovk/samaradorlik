package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET
import retrofit2.http.Query

interface ReportApi {

    @GET("reports/summary")
    suspend fun summary(
        @Query("from") from: String,
        @Query("to") to: String,
        @Query("department_id") departmentId: String? = null,
    ): ReportSummaryDto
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
