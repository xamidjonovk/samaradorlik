package uz.hokimiyat.feature.kanban.domain

import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

/**
 * Per-board configuration: filters + visible columns + sort. Mirrors
 * `KanbanViewConfig` in `shared/src/types/index.ts` and the runtime
 * defaults in `mobile/src/lib/kanbanFilters.ts`.
 *
 * Optional fields use `null` to mean "no filter applied" (parity with the
 * web type) and the empty string for `search` so the active-state check
 * stays a cheap `isNotEmpty()`.
 */
data class KanbanFilters(
    val priority: TaskPriority? = null,
    val type: TaskType? = null,
    val assigneeId: String? = null,
    val search: String = "",
) {
    fun isActive(): Boolean = priority != null || type != null || search.isNotEmpty()
}

enum class KanbanSort(val wire: String) {
    Priority("priority"),
    Deadline("deadline"),
    CreatedAt("created_at");

    companion object {
        private val byWire: Map<String, KanbanSort> = entries.associateBy(KanbanSort::wire)

        fun fromWire(wire: String): KanbanSort? = byWire[wire]
    }
}

data class KanbanViewConfig(
    val filters: KanbanFilters = KanbanFilters(),
    val visibleColumns: List<TaskStatus> = KANBAN_COLUMNS,
    val sort: KanbanSort = KanbanSort.Priority,
)

/**
 * Columns rendered on the kanban board, in display order. Mirrors the
 * actionable lifecycle states from TASK_FLOW.md §2.1; Created/Locked/
 * Cancelled/Archived fold back into the task list view. Blocked is a flag
 * (not a global state) so it doesn't get a column — flagged cards stay in
 * their underlying status column with a chip overlay.
 */
val KANBAN_COLUMNS: List<TaskStatus> = listOf(
    TaskStatus.Assigned,
    TaskStatus.InProgress,
    TaskStatus.InReview,
    TaskStatus.Completed,
)

val DEFAULT_VIEW_CONFIG: KanbanViewConfig = KanbanViewConfig()

/**
 * Coerce any partial config back to a fully populated one. Empty
 * `visibleColumns` means "the user has hidden every column" in TS — that's
 * surfaced as a UI bug there, so we recover the default list rather than
 * render an empty board.
 */
fun normalizeViewConfig(config: KanbanViewConfig): KanbanViewConfig =
    config.copy(
        visibleColumns = config.visibleColumns.takeIf { it.isNotEmpty() } ?: KANBAN_COLUMNS,
    )

/**
 * Structural equality on the normalized form. Used by the screen to detect
 * a "dirty" SavedView (unsaved edits relative to the persisted config).
 */
fun viewConfigEqual(a: KanbanViewConfig, b: KanbanViewConfig): Boolean =
    normalizeViewConfig(a) == normalizeViewConfig(b)
