package uz.hokimiyat.feature.tasks.domain

import javax.inject.Inject

/**
 * Pure-domain rules for task status transitions. Mirrors backend
 * `STATUS_TRANSITIONS` in `backend/app/domains/tasks/models.py` per
 * TASK_FLOW.md §3-§4. Backend stays the source of truth — this class is the
 * client-side gate so the UI can disable illegal transitions before the
 * round-trip.
 *
 * `Locked` has no public transitions (dependency service flips it). `Blocked`
 * is not a global state, so it's absent from the matrix.
 *
 * `needsReason` flags transitions that require a free-text justification —
 * cancellation captures `cancellation_reason` per §12.
 */
class TaskTransitionsUseCase @Inject constructor() {

    fun allowedTransitions(from: TaskStatus): Set<TaskStatus> = TRANSITIONS.getValue(from)

    fun canTransition(from: TaskStatus, to: TaskStatus): Boolean =
        to in TRANSITIONS.getValue(from)

    fun needsReason(from: TaskStatus, to: TaskStatus): Boolean =
        to == TaskStatus.Cancelled

    /**
     * projects-f9cv — `in_progress → in_review` opens an inline submission
     * form (optional comment + file attachments) instead of firing the
     * transition immediately. Both fields are optional; the form lets the
     * executor send context to the approver in the same round trip the
     * status changes.
     */
    fun needsReviewSubmission(from: TaskStatus, to: TaskStatus): Boolean =
        to == TaskStatus.InReview && from == TaskStatus.InProgress

    private companion object {
        val TRANSITIONS: Map<TaskStatus, Set<TaskStatus>> = mapOf(
            TaskStatus.Created to setOf(TaskStatus.Assigned, TaskStatus.Cancelled),
            TaskStatus.Locked to emptySet(),
            TaskStatus.Assigned to setOf(TaskStatus.InProgress, TaskStatus.Cancelled),
            TaskStatus.InProgress to setOf(TaskStatus.InReview, TaskStatus.Cancelled),
            TaskStatus.InReview to setOf(TaskStatus.Completed, TaskStatus.InProgress, TaskStatus.Cancelled),
            TaskStatus.Blocked to emptySet(),
            TaskStatus.Completed to setOf(TaskStatus.Archived),
            TaskStatus.Cancelled to setOf(TaskStatus.Archived),
            TaskStatus.Archived to emptySet(),
        )
    }
}
