package uz.hokimiyat.feature.reports.ui

import java.time.LocalDate
import uz.hokimiyat.core.common.error.AppError

/**
 * UI projection mirroring `mobile/app/reports.tsx`. The screen needs three
 * derived shapes the wire DTOs don't provide directly:
 *  * [summary] — totals + YoY-delta computed once from `current[] + yoy[]`
 *  * [topRows] — top-10 by completion percent, fed straight into the bar chart
 *  * [allRows] / [yoyByUserId] — backing data for the per-employee list with
 *    Δ% / Δh badges
 *
 * Loading/error/exporting are independent flags so the UI can keep showing
 * the cached snapshot while a refresh or export is in flight.
 */
data class ReportsUiState(
    val canView: Boolean = true,
    val canScopeDept: Boolean = false,
    val range: ReportRange = ReportRange.last30(),
    val departments: List<DepartmentChip> = emptyList(),
    val departmentId: String? = null,
    val summary: ReportSummary? = null,
    val topRows: List<KpiRow> = emptyList(),
    val allRows: List<KpiRow> = emptyList(),
    val yoyByUserId: Map<String, KpiRow> = emptyMap(),
    val isLoading: Boolean = true,
    val isExporting: Boolean = false,
    val error: AppError? = null,
    val exportEvent: ExportEvent? = null,
)

data class ReportRange(val from: LocalDate, val to: LocalDate) {
    companion object {
        fun last30(today: LocalDate = LocalDate.now()): ReportRange =
            ReportRange(from = today.minusDays(30), to = today)
    }
}

data class DepartmentChip(val id: String, val name: String)

/**
 * Aggregated header tile + YoY delta. `peopleCount` is the row count of
 * `current[]` — it's already what the mobile screen counts as "Xodimlar".
 */
data class ReportSummary(
    val peopleCount: Int,
    val assigned: Int,
    val done: Int,
    val blockers: Int,
    val completionPct: Double,
    val avgDelayHours: Double,
    val deltaCompletionPct: Double,
) {
    companion object {
        /** Mirrors the `summary` / `yoyTotals` reduce in `mobile/app/reports.tsx`. */
        fun from(current: List<KpiRow>, yoy: List<KpiRow>): ReportSummary {
            val totalAssigned = current.sumOf { it.assigned }
            val totalDone = current.sumOf { it.done }
            val totalBlockers = current.sumOf { it.blockers }
            val completionPct =
                if (totalAssigned > 0) totalDone * 100.0 / totalAssigned else 0.0
            val avgDelay =
                if (current.isEmpty()) 0.0
                else current.sumOf { it.avgDelayHours } / current.size
            val yoyAssigned = yoy.sumOf { it.assigned }
            val yoyDone = yoy.sumOf { it.done }
            val yoyCompletionPct =
                if (yoyAssigned > 0) yoyDone * 100.0 / yoyAssigned else 0.0
            return ReportSummary(
                peopleCount = current.size,
                assigned = totalAssigned,
                done = totalDone,
                blockers = totalBlockers,
                completionPct = completionPct,
                avgDelayHours = avgDelay,
                deltaCompletionPct = completionPct - yoyCompletionPct,
            )
        }
    }
}

data class KpiRow(
    val userId: String,
    val fullName: String,
    val email: String,
    val departmentId: String?,
    val assigned: Int,
    val done: Int,
    val completionPct: Double,
    val avgDelayHours: Double,
    val blockers: Int,
    val score: Double,
)

/**
 * One-shot signal emitted when [ReportsViewModel.exportXlsx] succeeds; the
 * route consumes it to launch ACTION_SEND, then calls
 * [ReportsViewModel.consumeExportEvent] so it isn't replayed on rotation.
 */
data class ExportEvent(val filePath: String)
