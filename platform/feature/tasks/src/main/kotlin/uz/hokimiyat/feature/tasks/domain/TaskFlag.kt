package uz.hokimiyat.feature.tasks.domain

/**
 * Sub-state flags per TASK_FLOW.md §2.2. Non-blocking — combine freely with
 * any [TaskStatus]. Wire values mirror backend `TaskFlagType` in
 * `backend/app/domains/tasks/models.py`. The server publishes only the
 * active set (`resolved_at IS NULL`) on `TaskOut.active_flags`.
 */
enum class TaskFlag(val wire: String) {
    Delayed("delayed"),
    Blocked("blocked"),
    Escalated("escalated");

    companion object {
        private val byWire: Map<String, TaskFlag> = entries.associateBy(TaskFlag::wire)

        /** Wire-string → enum, or `null` if the backend introduced a flag we don't model yet. */
        fun fromWire(wire: String): TaskFlag? = byWire[wire]
    }
}
