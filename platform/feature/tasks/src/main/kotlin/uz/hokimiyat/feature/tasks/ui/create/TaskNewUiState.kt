package uz.hokimiyat.feature.tasks.ui.create

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.tasks.domain.TaskPriority

/**
 * Screen state for `TaskNewScreen`. Mirrors the field set of
 * `mobile/app/tasks/new.tsx`: title, description, priority, deadline
 * preset, assignees. Keeps the picker list + selection split so search
 * filtering happens in the screen layer without re-fetching users.
 *
 * `forbidden` is true when the cached session role lacks task-create
 * permission. The screen renders a static "no permission" panel and the
 * submit path is short-circuited.
 */
data class TaskNewUiState(
    val title: String = "",
    val description: String = "",
    val priority: TaskPriority = TaskPriority.Medium,
    val deadlinePreset: DeadlinePreset = DeadlinePreset.None,
    val deadline: Instant? = null,
    val assignees: List<UserPickerItem> = emptyList(),
    val selectedAssigneeIds: Set<String> = emptySet(),
    val assigneeSearch: String = "",
    val isLoadingUsers: Boolean = false,
    val usersError: AppError? = null,
    val titleError: TitleError? = null,
    val assigneeError: AssigneeError? = null,
    val isSubmitting: Boolean = false,
    val submitError: AppError? = null,
    val createdTaskId: String? = null,
    val forbidden: Boolean = false,
    /**
     * projects-l34g: when non-null, the form spawns a sub-task. Forwarded
     * to `TaskCreateBody.parentTaskId` on submit. Mirrors frontend's
     * `CreateTaskForm({ parentTaskId })` flow — silent in the UI, just
     * scopes the create payload under the parent task.
     */
    val parentTaskId: String? = null,
    /**
     * samaradorlik-wnk: the parent task's deadline, fetched on init when
     * [parentTaskId] is set. Sub-task deadline presets are clamped to this
     * window so the user can't pick a date beyond the parent (which the
     * backend would 400). Null → parent is open-ended, no clamp applies.
     */
    val parentDeadline: Instant? = null,
    /** Set when a chosen preset had to be clamped down to [parentDeadline]. */
    val deadlineError: DeadlineError? = null,
) {
    /**
     * Filtered + sorted picker view. Drops users whose name/email don't
     * match the search query (case-insensitive). The screen uses this to
     * render rows; ViewModel state stays in [assignees] + [assigneeSearch].
     */
    val visibleAssignees: List<UserPickerItem>
        get() {
            val query = assigneeSearch.trim().lowercase()
            if (query.isEmpty()) return assignees
            return assignees.filter { item ->
                item.fullName.lowercase().contains(query) ||
                    item.email.lowercase().contains(query)
            }
        }
}

data class UserPickerItem(
    val id: String,
    val fullName: String,
    val email: String,
    val role: String,
)

enum class DeadlinePreset { None, Today, Tomorrow, Plus3, Plus7, Custom }

enum class TitleError {
    /** Title shorter than the 3-char minimum enforced by `createTaskSchema`. */
    TooShort,
}

enum class AssigneeError {
    /** No assignees selected — server rejects with `assignee_ids must have ≥1`. */
    Empty,
}

enum class DeadlineError {
    /** Chosen deadline exceeded the parent task's deadline; clamped to it. */
    ExceedsParent,
}
