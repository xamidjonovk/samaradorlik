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
    /**
     * projects-raq5: ids of tasks whose `lastCommentAt` is newer than the
     * locally-stored last-seen-at. Driven by [AppPreferences.taskCommentSeen]
     * — backend has no read-tracking table.
     */
    val unreadCommentTaskIds: Set<String> = emptySet(),
    /**
     * Voicely M1 greeting header. [greetingName] is the signed-in user's first
     * name ("Salom, {name} 👋"); [avatarInitial] the 1–2 char monogram for the
     * top-right gradient avatar. Both blank until the profile resolves.
     */
    val greetingName: String = "",
    val avatarInitial: String = "",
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
    /** projects-wtrk: relative direction so the row badge can mark inbound vs outgoing. */
    val direction: TaskDirection = TaskDirection.None,
    /**
     * projects-raq5: comment thread counters. `lastCommentAt` is null when no
     * comments exist. The list screen pairs these with a per-user
     * "last seen" map (DataStore) to render an unread dot — backend has no
     * read tracking.
     */
    val commentCount: Int = 0,
    val lastCommentAt: Instant? = null,
)


/**
 * projects-wtrk: classification of a task relative to the current user, drives
 * the leading row marker on the list.
 *   Inbound  → I'm an assignee (someone delegated to me)
 *   Outgoing → I'm the creator and not an assignee (I delegated to someone)
 *   Self     → I'm both creator and assignee (rare)
 *   None     → I'm neither (admin/observer view)
 */
enum class TaskDirection { Inbound, Outgoing, Self, None }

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
