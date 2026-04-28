package uz.hokimiyat.feature.tasks.domain

/**
 * Lifecycle states a task moves through. Wire values match the backend's
 * `TaskStatus` enum in `backend/app/models/task.py` and the mobile string
 * literals in `mobile/src/types`. Repository-layer mappers translate the
 * raw `TaskDto.status` String at the network boundary.
 */
enum class TaskStatus(val wire: String) {
    Created("created"),
    Assigned("assigned"),
    InProgress("in_progress"),
    Blocker("blocker"),
    Review("review"),
    Overdue("overdue"),
    Done("done"),
    Archived("archived");

    companion object {
        private val byWire: Map<String, TaskStatus> = entries.associateBy(TaskStatus::wire)

        /** Wire-string → enum, or `null` if the backend introduced a state we don't model yet. */
        fun fromWire(wire: String): TaskStatus? = byWire[wire]
    }
}
