package uz.hokimiyat.feature.tasks.domain

import javax.inject.Inject

/**
 * Pure-domain rules for task status transitions. Mirrors
 * `mobile/src/lib/taskTransitions.ts`, which itself mirrors backend
 * `STATUS_TRANSITIONS` in `backend/app/models/task.py`. The backend stays
 * the source of truth — this class is the client-side gate so the UI can
 * disable illegal transitions before round-tripping.
 *
 * `needsReason` flags transitions that require a free-text justification
 * before they can be persisted (overdue in or out — the rest are silent).
 */
class TaskTransitionsUseCase @Inject constructor() {

    fun allowedTransitions(from: TaskStatus): Set<TaskStatus> = TRANSITIONS.getValue(from)

    fun canTransition(from: TaskStatus, to: TaskStatus): Boolean =
        to in TRANSITIONS.getValue(from)

    fun needsReason(from: TaskStatus, to: TaskStatus): Boolean =
        to == TaskStatus.Overdue || from == TaskStatus.Overdue

    private companion object {
        // Keep order aligned with mobile/src/lib/taskTransitions.ts so a
        // diff against the TS source is a 1:1 read.
        val TRANSITIONS: Map<TaskStatus, Set<TaskStatus>> = mapOf(
            TaskStatus.Created to setOf(TaskStatus.Assigned),
            TaskStatus.Assigned to setOf(TaskStatus.InProgress, TaskStatus.Overdue),
            TaskStatus.InProgress to setOf(TaskStatus.Blocker, TaskStatus.Review, TaskStatus.Overdue),
            TaskStatus.Blocker to setOf(TaskStatus.InProgress),
            TaskStatus.Review to setOf(TaskStatus.Done, TaskStatus.InProgress),
            TaskStatus.Overdue to setOf(TaskStatus.InProgress, TaskStatus.Archived),
            TaskStatus.Done to setOf(TaskStatus.Archived),
            TaskStatus.Archived to emptySet(),
        )
    }
}
