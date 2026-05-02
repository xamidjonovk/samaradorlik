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
    /** projects-rl1p: root → parent → current breadcrumb (excludes self at the tail). */
    val ancestors: List<TaskAncestorModel> = emptyList(),
    /** projects-rl1p: direct sub-tasks under this task. */
    val children: List<TaskChildModel> = emptyList(),
    /**
     * projects-l350: latest REJECTED approval — surfaced on the detail
     * screen as a persistent banner so creator + every assignee in the
     * delegation chain can see why the task was sent back, even after the
     * status drops to in_progress for the resubmit cycle.
     */
    val lastRejection: TaskRejectionModel? = null,
    /**
     * projects-l34g: viewer is creator or assignee on a non-terminal task.
     * Drives the "Sub-topshiriq yaratish" CTA — mirrors frontend's
     * `(isAssignee || isCreator) && !isTerminal` gate.
     */
    val canCreateSubtask: Boolean = false,
)


/**
 * projects-l350: latest REJECTED approval projection for the detail screen.
 * Carries only what the banner renders; lookups for the approver's display
 * name happen at render time against the assignee list.
 */
data class TaskRejectionModel(
    val approverId: String,
    val round: Int,
    val reason: String?,
    val decidedAt: Instant?,
)


data class TaskAncestorModel(
    val id: String,
    val title: String,
    val status: TaskStatus,
)


data class TaskChildModel(
    val id: String,
    val title: String,
    val status: TaskStatus,
    val deadline: Instant?,
    /**
     * projects-r4x6: nesting depth in the descendant subtree (0 = direct
     * child). Drives the indentation rendered by the detail screen so the
     * ancestor sees the full hierarchy, including sub-tasks delegated by
     * other users that don't appear in their flat list.
     */
    val depth: Int = 0,
    /** projects-r4x6: parent within the subtree (NULL for direct children of the detail task). */
    val parentTaskId: String? = null,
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
    /** projects-rl1p: NULL when this is a root task. */
    val parentTaskId: String? = null,
)

data class TaskDetailAssignee(
    val userId: String,
    val fullName: String,
    val email: String,
    val isResponsible: Boolean,
    val initial: String,
)

/**
 * In-flight or pending status transition. The form rendered by the screen
 * depends on [kind]:
 *  - [TransitionFormKind.None]      — no inline form; mutation already firing.
 *  - [TransitionFormKind.Reason]    — required ≥3-char justification (cancel).
 *  - [TransitionFormKind.Review]    — projects-f9cv send-for-review submission;
 *    optional comment + queued file attachments uploaded before the status
 *    transition fires.
 */
data class PendingTransition(
    val to: TaskStatus,
    val kind: TransitionFormKind = TransitionFormKind.None,
    val reason: String = "",
    val comment: String = "",
    /** projects-f9cv: files queued by the picker, not yet uploaded. */
    val pendingFiles: List<PendingFile> = emptyList(),
    /** projects-f9cv: ids of files already uploaded for this submission. */
    val uploadedAttachmentIds: List<String> = emptyList(),
    val isSubmitting: Boolean = false,
) {
    /** Convenience kept for backwards-readable call sites in the screen. */
    val needsReason: Boolean get() = kind == TransitionFormKind.Reason
    val needsReviewSubmission: Boolean get() = kind == TransitionFormKind.Review
}

enum class TransitionFormKind { None, Reason, Review }

/**
 * projects-f9cv — file the user picked from the system picker, awaiting
 * upload. Carries display metadata so the form can render a chip without
 * re-querying the [android.content.ContentResolver]. [uri] is opaque to the
 * UI layer and forwarded to the ViewModel for byte resolution.
 */
data class PendingFile(
    val uri: String,
    val name: String,
    val sizeBytes: Long,
    val contentType: String?,
)
