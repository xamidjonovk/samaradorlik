package uz.hokimiyat.feature.tasks.ui.detail

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus

/**
 * Screen state for `TaskDetailScreen`. Mirrors the read-only scope of
 * `mobile/app/tasks/[id].tsx`: header card (status + priority + blockers),
 * deadline tile, description, assignees list, and the status-transition
 * sheet. Deadline-extension and chat live behind future issues.
 *
 * `transition` carries the in-flight status mutation so the screen can
 * disable buttons + drive the reason field. `error` is rendered as a soft
 * banner — failed loads keep the cached body visible.
 */
data class TaskDetailUiState(
    val task: TaskDetailModel? = null,
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val error: AppError? = null,
    val transition: PendingTransition? = null,
    val transitionError: AppError? = null,
)

data class TaskDetailModel(
    val id: String,
    val title: String,
    val description: String?,
    val status: TaskStatus,
    val priority: TaskPriority,
    val deadline: Instant?,
    val activeBlockerCount: Int,
    val flags: List<TaskFlag>,
    val overdueReason: String?,
    val tags: List<String>,
    val createdAt: Instant,
    val completedAt: Instant?,
    val assignees: List<TaskDetailAssignee>,
    val allowedTransitions: List<TaskStatus>,
)

data class TaskDetailAssignee(
    val userId: String,
    val fullName: String,
    val email: String,
    val isResponsible: Boolean,
    val initial: String,
)

/**
 * In-flight or pending status transition. When [needsReason] is true the
 * screen renders a reason field instead of an immediate confirm — the
 * mutation only fires once the user submits ≥3 chars of text.
 */
data class PendingTransition(
    val to: TaskStatus,
    val needsReason: Boolean,
    val reason: String = "",
    val isSubmitting: Boolean = false,
)
