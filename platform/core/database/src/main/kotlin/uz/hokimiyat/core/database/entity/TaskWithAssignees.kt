package uz.hokimiyat.core.database.entity

import androidx.room.Embedded
import androidx.room.Relation

/**
 * Aggregate read of a task plus its assignees. Powers list/detail queries
 * where the row + its people render together — saves the consumer from
 * issuing one followup query per task.
 */
data class TaskWithAssignees(
    @Embedded val task: TaskEntity,
    @Relation(
        parentColumn = "id",
        entityColumn = "task_id",
    )
    val assignees: List<TaskAssigneeEntity>,
)
