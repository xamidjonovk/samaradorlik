package uz.hokimiyat.feature.tasks.domain

/**
 * Workflow shape of a task. Wire values match backend `TaskType` and the
 * mobile string literals — the kanban filter chips cycle through these and
 * server queries pass the `wire` value verbatim.
 */
enum class TaskType(val wire: String) {
    Simple("simple"),
    Linked("linked"),
    Urgent("urgent"),
    Recurring("recurring"),
    Team("team");

    companion object {
        private val byWire: Map<String, TaskType> = entries.associateBy(TaskType::wire)

        fun fromWire(wire: String): TaskType? = byWire[wire]
    }
}
