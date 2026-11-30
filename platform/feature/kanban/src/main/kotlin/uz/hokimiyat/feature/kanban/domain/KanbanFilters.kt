package uz.hokimiyat.feature.kanban.domain

import java.time.Instant

/**
 * Pure filter pipeline. Mirrors `applyFilters` in
 * `mobile/src/lib/kanbanFilters.ts`:
 *  - priority / type are exact matches
 *  - assigneeId matches if any assignee on the task carries that user id
 *  - search is a case-insensitive substring over title + description,
 *    trimmed (so a query of `"   "` is treated as no search)
 */
fun applyFilters(tasks: List<KanbanCard>, config: KanbanViewConfig): List<KanbanCard> {
    val filters = config.filters
    val needle = filters.search.trim().lowercase()
    return tasks.filter { task ->
        if (filters.priority != null && task.priority != filters.priority) return@filter false
        if (filters.type != null && task.type != filters.type) return@filter false
        if (filters.assigneeId != null && filters.assigneeId !in task.assigneeIds) return@filter false
        if (needle.isNotEmpty()) {
            val hay = buildString {
                append(task.title)
                append(' ')
                append(task.description.orEmpty())
            }.lowercase()
            if (needle !in hay) return@filter false
        }
        true
    }
}

/**
 * Pure sort. Mirrors `sortTasks` in `mobile/src/lib/kanbanFilters.ts`:
 *  - **Priority**: high → medium → low, breaking ties on the earlier
 *    deadline; tasks without deadlines tie among themselves.
 *  - **Deadline**: earliest first, with deadline-bearing tasks always
 *    ahead of deadline-less ones (mirrors the `-1 / 1` rule on web).
 *  - **CreatedAt**: most-recently-created first.
 *
 * Returns a new list — never mutates the input.
 */
fun sortTasks(tasks: List<KanbanCard>, sort: KanbanSort): List<KanbanCard> = when (sort) {
    KanbanSort.Priority -> tasks.sortedWith(
        compareBy<KanbanCard> { it.priority.order }
            .thenComparator { a, b -> compareDeadlinesPriorityTie(a.deadline, b.deadline) },
    )
    KanbanSort.Deadline -> tasks.sortedWith(
        Comparator { a, b -> compareDeadlinesDeadlineSort(a.deadline, b.deadline) },
    )
    KanbanSort.CreatedAt -> tasks.sortedByDescending { it.createdAt }
}

private fun compareDeadlinesPriorityTie(a: Instant?, b: Instant?): Int {
    if (a != null && b != null) return a.compareTo(b)
    return 0
}

private fun compareDeadlinesDeadlineSort(a: Instant?, b: Instant?): Int {
    if (a != null && b != null) return a.compareTo(b)
    if (a != null) return -1
    if (b != null) return 1
    return 0
}
