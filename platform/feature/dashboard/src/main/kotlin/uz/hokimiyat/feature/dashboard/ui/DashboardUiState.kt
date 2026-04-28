package uz.hokimiyat.feature.dashboard.ui

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus

/**
 * UI projection of `core:data` [uz.hokimiyat.core.data.repository.dashboard.DashboardSummary]
 * with wire strings already mapped to typed enums for chip/donut rendering.
 *
 * Mirrors `mobile/app/dashboard.tsx` shape: KPI scalars, donut buckets, and
 * the two task lists (urgent-24h + overdue). Loading vs cached-with-error
 * follows the soft-error pattern from [uz.hokimiyat.feature.tasks.ui.list.TaskListUiState]:
 * a [DashboardSummary] cached snapshot keeps rendering while [error] surfaces
 * the latest network failure as a banner.
 */
data class DashboardUiState(
    val greetingName: String? = null,
    val summary: DashboardSummary = DashboardSummary.Empty,
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val error: AppError? = null,
)

/**
 * Feature-side projection of the repository summary. Statuses with no
 * mapping to [TaskStatus] are dropped on the way in — the donut would have
 * no color for them anyway.
 */
data class DashboardSummary(
    val total: Int,
    val inProgress: Int,
    val overdue: Int,
    val done: Int,
    val blocker: Int,
    val completionRate: Int,
    val statusDistribution: List<StatusBucket>,
    val urgent: List<UrgentTask>,
    val overdueList: List<OverdueTask>,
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

data class StatusBucket(
    val status: TaskStatus,
    val value: Int,
)

data class UrgentTask(
    val id: String,
    val title: String,
    val deadline: Instant,
    val primaryAssigneeName: String?,
)

data class OverdueTask(
    val id: String,
    val title: String,
    val priority: TaskPriority,
    val deadline: Instant,
    val assigneeNamesJoined: String,
)
