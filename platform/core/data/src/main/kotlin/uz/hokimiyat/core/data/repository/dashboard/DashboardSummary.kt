package uz.hokimiyat.core.data.repository.dashboard

import java.time.Instant

/**
 * KPI projection rendered by the dashboard screen.
 *
 * Matches the aggregates computed in `mobile/app/dashboard.tsx` directly
 * from the cached `tasks` list — there is no separate `/dashboard/summary`
 * endpoint; deriving from [uz.hokimiyat.core.data.repository.TaskRepository]
 * keeps native and React Native in lockstep on the numbers and means a WS
 * task event already invalidates the dashboard via the same Room flow.
 *
 * Status / priority are kept as their raw wire strings — `core:data` cannot
 * reach into `feature:tasks` for the typed enums without creating a cycle.
 * The screen layer (P6.2) maps to TaskStatus / TaskPriority for rendering.
 */
data class DashboardSummary(
    val total: Int,
    val inProgress: Int,
    val overdue: Int,
    /** Tasks with a non-null `completedAt` — mirrors mobile's `done` count. */
    val done: Int,
    val blocker: Int,
    /** Integer percent 0..100; 0 when [total] == 0. */
    val completionRate: Int,
    val statusDistribution: List<StatusBucket>,
    val urgent: List<DashboardTaskRow>,
    val overdueList: List<DashboardTaskRow>,
) {
    companion object {
        val Empty: DashboardSummary = DashboardSummary(
            total = 0,
            inProgress = 0,
            overdue = 0,
            done = 0,
            blocker = 0,
            completionRate = 0,
            statusDistribution = emptyList(),
            urgent = emptyList(),
            overdueList = emptyList(),
        )
    }
}

/**
 * Single slice of the donut chart. [status] is the raw wire string;
 * [value] is the count of tasks in that bucket. Sorted descending by
 * [value] so the largest slice draws first.
 */
data class StatusBucket(
    val status: String,
    val value: Int,
)

/**
 * Lightweight row for the urgent / overdue lists. Carries enough to render
 * the dashboard cards without a separate fetch — primary assignee is the
 * first row from the relation, matching mobile.
 */
data class DashboardTaskRow(
    val id: String,
    val title: String,
    val status: String,
    val priority: String,
    val deadline: Instant,
    val primaryAssigneeName: String?,
    val assigneeNamesJoined: String,
)
