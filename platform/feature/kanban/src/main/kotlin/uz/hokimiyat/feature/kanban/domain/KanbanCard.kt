package uz.hokimiyat.feature.kanban.domain

import java.time.Instant
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

/**
 * Domain projection of a task as the kanban filter/sort pipeline sees it.
 * Mirrors the shape of `Task` from `shared/src/types/index.ts` reduced to
 * the fields [applyFilters] and [sortTasks] actually read — keeps the pure
 * domain layer free of network/Room types.
 */
data class KanbanCard(
    val id: String,
    val title: String,
    val description: String?,
    val status: TaskStatus,
    val priority: TaskPriority,
    val type: TaskType,
    val deadline: Instant?,
    val createdAt: Instant,
    val assigneeIds: List<String>,
    val flags: List<TaskFlag> = emptyList(),
)
