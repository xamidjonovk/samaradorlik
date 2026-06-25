package uz.hokimiyat.feature.tasks.domain

/**
 * Task urgency tier. Wire values match backend `TaskPriority` enum and the
 * mobile string literals in `mobile/src/types`. `order` mirrors
 * `PRIORITY_ORDER` in `mobile/src/lib/taskLabels.ts` — used for stable
 * ordering when deadlines tie.
 */
enum class TaskPriority(val wire: String, val order: Int) {
    High("high", 0),
    Medium("medium", 1),
    Low("low", 2);

    companion object {
        private val byWire: Map<String, TaskPriority> = entries.associateBy(TaskPriority::wire)

        fun fromWire(wire: String): TaskPriority? = byWire[wire]
    }
}
