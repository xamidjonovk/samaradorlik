package uz.hokimiyat.feature.tasks.ui.detail

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

// projects-q7t9.3: executor work-response composer + chronological list.
// Replaces the prior pattern of stuffing comment + files into the IN_REVIEW
// transition. Status changes stay payload-free.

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
    /** projects-q7t9.3: chronological list of executor responses on this task. */
    val responses: List<TaskResponseModel> = emptyList(),
    /**
     * projects-q7t9.3: in-flight executor response composer. Visible only when
     * task.status === IN_PROGRESS AND viewer is an assignee.
     */
    val responseDraft: ResponseDraft = ResponseDraft(),
    /** projects-q7t9.3: viewer is an assignee on the task — gates the composer. */
    val canSubmitResponse: Boolean = false,
    /**
     * projects-xehn: aggregated TaskResponses from this task's descendant
     * subtree, grouped per sub-task. Empty when caller is outside the
     * creator chain (backend 403) or no descendant has responded.
     */
    val descendantResponseGroups: List<DescendantResponseGroup> = emptyList(),
    /**
     * projects-3dz9: in-flight attachment download id (`taskId:fileId`) so
     * the row renders a spinner instead of a tap target while bytes stream.
     */
    val downloadingAttachmentKey: String? = null,
    /** projects-3dz9: signal to open a freshly downloaded attachment. */
    val openAttachment: OpenAttachmentEvent? = null,
    /** projects-3dz9: last download failure, surfaced as a soft banner. */
    val attachmentError: AppError? = null,
    /**
     * projects-2jnn.5: chronological comment thread (asc by created_at). The
     * tail entry may be an optimistic insert (id starts with "tmp-") while the
     * server round-trip is in flight.
     */
    val comments: List<TaskCommentModel> = emptyList(),
    /**
     * projects-2jnn.5: cumulative paging size driving the next list call. The
     * list endpoint is asc + paginated; pulling older messages just bumps
     * page_size on the next refetch instead of merging windows client-side.
     */
    val commentPageSize: Int = COMMENT_PAGE_DEFAULT,
    /** projects-2jnn.5: total messages on the server — drives the "Eskilarni" CTA. */
    val commentTotal: Int = 0,
    val commentDraft: CommentDraft = CommentDraft(),
    /**
     * projects-2jnn.5: viewer can post a comment iff they're a participant
     * (creator or assignee). Mirrors backend `_can_access_task_comments` for
     * non-super-admins; the platform doesn't carry a role flag, so super-admin
     * UX is server-gated only.
     */
    val canPostComment: Boolean = false,
    /**
     * projects-2jnn.5: signed-in user id, exposed so the comment thread can
     * render the viewer's own messages right-aligned (mirrors the frontend
     * `isMine` carve-out). Null until [AuthRepository.userIdFlow] emits.
     */
    val viewerId: String? = null,
    /**
     * projects-2jnn.5: list refresh state — null when idle, populated for an
     * inline error banner when the (re)load fails. Distinct from [error] so
     * a stale comment list doesn't suppress the cached task body's banner.
     */
    val commentsError: AppError? = null,
    /**
     * projects-vn02: server-side most-recent comment timestamp on the task,
     * surfaced so the detail screen's "Izohlar" tab can render an unread dot
     * by comparing against the locally-stored last-seen-at.
     */
    val lastCommentAt: Instant? = null,
    /**
     * projects-vn02: true when [lastCommentAt] is newer than the locally
     * stored last-seen-at for this task. Cleared once the user activates
     * the Izohlar tab — the route notifies the ViewModel to bump seen.
     */
    val hasUnreadComments: Boolean = false,
    /**
     * Web-parity: full approval chain, fetched only when status === in_review.
     * The screen renders the latest round's L0 row as the "Tasdiqlovchi" line.
     */
    val approvals: List<TaskApprovalModel> = emptyList(),
    /**
     * Web-parity: viewer is the task creator. Currently unused for gating
     * beyond createSubtask (which has its own flag) but exposed so the screen
     * can mirror frontend's `isCreator` carve-outs without re-deriving.
     */
    val viewerIsCreator: Boolean = false,
    /**
     * Web-parity ("Men bajardim", TASK_FLOW.md §5): viewer is an executor whose
     * own per-executor row is not yet COMPLETED while the task is IN_PROGRESS.
     */
    val canSelfComplete: Boolean = false,
    /**
     * Web-parity: every executor row is COMPLETED — gates the "Ko'rikka
     * yuborish" CTA. When false while the viewer is an executor, the screen
     * shows the "awaiting executors" hint instead.
     */
    val allExecutorsDone: Boolean = false,
    /**
     * Web-parity (canApproveNow): viewer may approve/reject the in_review task.
     * Backend re-checks the pending-approver pointer (not cached on-device), so
     * this approximates via creator identity + status; server is the gate.
     */
    val canApproveReject: Boolean = false,
    /** Web-parity: in-flight approve/reject mutation — disables the CTA row. */
    val approvalSubmitting: Boolean = false,
    /**
     * Web-parity: non-null when the reject reason form is open. Holds the
     * ≥3-char justification the rejecter must supply (web opens a prompt).
     */
    val rejectReason: String? = null,
    /** Web-parity: last approve/reject failure, surfaced as a soft banner. */
    val approvalError: AppError? = null,
    /**
     * samaradorlik-y03: executor removal-request action (TASK_FLOW.md §8).
     * `canRequestRemoval` mirrors web `removalEligible` (assignee, non-creator,
     * non-terminal, non-locked). `removalReason` is non-null while the reason
     * form is open (≥3-char justification). `removalRequested` is a one-shot
     * flag raised on success so the screen can show a confirmation.
     */
    val canRequestRemoval: Boolean = false,
    val removalReason: String? = null,
    val removalSubmitting: Boolean = false,
    val removalError: AppError? = null,
    val removalRequested: Boolean = false,
)

/**
 * Web-parity projection of one approval-chain row (`GET /tasks/{id}/approvals`).
 * The approver display name is resolved at render time against the assignee
 * list, mirroring the web drawer.
 */
data class TaskApprovalModel(
    val id: String,
    val level: Int,
    val round: Int,
    val approverId: String?,
    /** Backend-resolved approver display name; preferred over the assignee lookup. */
    val approverName: String?,
    val decision: String?,
    val reason: String?,
)

const val COMMENT_PAGE_DEFAULT: Int = 50

/**
 * projects-2jnn.5 — single thread row. `authorFullName` is server-resolved
 * (mirrors the executor-response model); avatar initial is computed at render
 * time so the model stays UI-agnostic.
 */
data class TaskCommentModel(
    val id: String,
    val taskId: String,
    val authorId: String,
    val authorFullName: String,
    val content: String,
    val createdAt: Instant,
)

/**
 * projects-2jnn.5 — composer state for the comment thread. Submit is gated
 * on a non-blank trimmed body; failures restore the draft and surface as
 * [error] under the input.
 */
data class CommentDraft(
    val content: String = "",
    val isSubmitting: Boolean = false,
    val error: AppError? = null,
)


data class DescendantResponseGroup(
    val subTaskId: String,
    val subTaskTitle: String,
    val depth: Int,
    val items: List<TaskResponseModel>,
)


data class TaskResponseModel(
    val id: String,
    val authorId: String,
    /**
     * projects-3f0g: backend-resolved author display name, embedded so the
     * UI can render it without joining the root task's assignees (which
     * don't include sub-task executors on descendant responses).
     */
    val authorFullName: String,
    val comment: String?,
    val createdAt: Instant,
    val files: List<TaskResponseFileModel> = emptyList(),
    // samaradorlik-6fo: Gemini relevance analysis (may still be pending).
    val relevanceScore: Int? = null,
    val relevanceVerdict: String? = null,
    val relevanceReasoning: String? = null,
    val relevanceStatus: String = "pending",
)


data class TaskResponseFileModel(
    val id: String,
    /**
     * projects-3dz9: which task the file lives under. For own-task responses
     * this matches the detail task; for descendant responses it's the
     * sub-task's id. The download endpoint is `tasks/{taskId}/files/{id}`.
     */
    val taskId: String,
    val filename: String,
    val sizeBytes: Long,
)


/**
 * projects-3dz9 — single-shot signal that an attachment finished downloading
 * to [filePath] and should be opened by the OS. Mirrors ReportsUiState's
 * exportEvent: the Route consumes it via FileProvider+ACTION_VIEW and calls
 * back into the ViewModel to clear the field.
 */
data class OpenAttachmentEvent(
    val filePath: String,
    val contentType: String?,
)


/**
 * projects-q7t9.3 — composer state for the executor's work response. Files
 * are uploaded eagerly so size/ownership checks fail fast; submit groups the
 * collected ids into a TaskResponse via createResponse.
 */
data class ResponseDraft(
    val comment: String = "",
    val pendingFiles: List<PendingFile> = emptyList(),
    val uploadedAttachmentIds: List<String> = emptyList(),
    val isSubmitting: Boolean = false,
    val error: AppError? = null,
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
    /** Web-parity: workflow shape (Oddiy / Bog'liq / …) — outline badge in header. */
    val type: TaskType,
    val deadline: Instant?,
    val activeBlockerCount: Int,
    val flags: List<TaskFlag>,
    val overdueReason: String?,
    val tags: List<String>,
    val createdAt: Instant,
    val completedAt: Instant?,
    /** samaradorlik-a4g: cancellation metadata (null unless status == cancelled). */
    val cancelledAt: Instant? = null,
    val cancellationReason: String? = null,
    val assignees: List<TaskDetailAssignee>,
    val allowedTransitions: List<TaskStatus>,
    /** Web-parity: task creator id — drives isCreator gates. */
    val creatorId: String? = null,
    /** projects-rl1p: NULL when this is a root task. */
    val parentTaskId: String? = null,
)

data class TaskDetailAssignee(
    val userId: String,
    val fullName: String,
    val email: String,
    val isResponsible: Boolean,
    val initial: String,
    /** Web-parity: per-executor lifecycle status (TASK_FLOW.md §5). */
    val status: TaskStatus,
    /** Web-parity: FCM delivery outcome wire string (null → pending). */
    val notificationOutcome: String? = null,
    /** Web-parity: reason the FCM send was skipped, if any. */
    val notificationSkipReason: String? = null,
)

/**
 * In-flight or pending status transition. The form rendered by the screen
 * depends on [kind]:
 *  - [TransitionFormKind.None]      — no inline form; mutation already firing.
 *  - [TransitionFormKind.Reason]    — required ≥3-char justification (cancel).
 *
 * projects-q7t9.3: send-for-review no longer carries comment/attachments —
 * executor submits a TaskResponse separately while task is IN_PROGRESS.
 */
data class PendingTransition(
    val to: TaskStatus,
    val kind: TransitionFormKind = TransitionFormKind.None,
    val reason: String = "",
    val isSubmitting: Boolean = false,
) {
    val needsReason: Boolean get() = kind == TransitionFormKind.Reason
}

enum class TransitionFormKind { None, Reason }

/**
 * projects-q7t9.3 — file the user picked from the system picker, awaiting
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
