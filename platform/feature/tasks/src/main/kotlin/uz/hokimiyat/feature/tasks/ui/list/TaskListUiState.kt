package uz.hokimiyat.feature.tasks.ui.list

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus

/**
 * Screen state for `TaskListScreen`. Mirrors the Hook Form scope of
 * `mobile/app/tasks/index.tsx`: filter chips for status + priority, debounced
 * search, server total vs. shown count, refreshing flag for pull-to-refresh.
 *
 * `error` is a soft banner — kept alongside [items] so a failed refresh still
 * shows the cached list underneath rather than blanking the screen.
 */
data class TaskListUiState(
    val items: List<TaskListItem> = emptyList(),
    val total: Int = 0,
    val statusFilter: TaskStatus? = null,
    val priorityFilter: TaskPriority? = null,
    val searchQuery: String = "",
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val error: AppError? = null,
)

/**
 * Flat row projection. Keeps the Compose layer free of Room/Domain types so
 * previews don't need a database fixture.
 */
data class TaskListItem(
    val id: String,
    val title: String,
    val status: TaskStatus,
    val priority: TaskPriority,
    val deadline: Instant?,
    val activeBlockerCount: Int,
    val flags: List<TaskFlag>,
    val assignees: List<TaskAssigneeChip>,
)

data class TaskAssigneeChip(
    val userId: String,
    val initial: String,
)

internal val STATUS_FILTER_CHIPS: List<TaskStatus> = listOf(
    TaskStatus.Assigned,
    TaskStatus.InProgress,
    TaskStatus.InReview,
    TaskStatus.Completed,
    TaskStatus.Cancelled,
)

internal val PRIORITY_FILTER_CHIPS: List<TaskPriority> = listOf(
    TaskPriority.High,
    TaskPriority.Medium,
    TaskPriority.Low,
)
