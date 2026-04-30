package uz.hokimiyat.feature.tasks.domain

/**
 * Lifecycle states a task moves through. Wire values mirror backend
 * `TaskStatus` in `backend/app/domains/tasks/models.py` per TASK_FLOW.md §2.1.
 *
 * `Locked` is a dependency gate (§11) — a child task stays Locked while any
 * parent is not yet Completed; the dependency service flips it to Assigned
 * automatically. `Blocked` is a per-executor value (TaskAssignee.status) and
 * never appears on Task.status; task-level "blocked" rides on TaskFlag, not
 * status. Kept here so wire decoding of executor rows shares this enum.
 */
enum class TaskStatus(val wire: String) {
    Created("created"),
    Locked("locked"),
    Assigned("assigned"),
    InProgress("in_progress"),
    Blocked("blocked"),
    InReview("in_review"),
    Completed("completed"),
    Cancelled("cancelled"),
    Archived("archived");

    companion object {
        private val byWire: Map<String, TaskStatus> = entries.associateBy(TaskStatus::wire)

        /** Wire-string → enum, or `null` if the backend introduced a state we don't model yet. */
        fun fromWire(wire: String): TaskStatus? = byWire[wire]
    }
}
