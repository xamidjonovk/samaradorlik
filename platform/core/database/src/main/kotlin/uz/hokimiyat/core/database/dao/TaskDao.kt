package uz.hokimiyat.core.database.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.database.entity.TaskAssigneeEntity
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees

/**
 * Tasks + assignees behave as one aggregate from the consumer's perspective.
 * The `*WithAssignees` queries return them together; raw entity getters exist
 * for repository internals + tests.
 */
@Dao
interface TaskDao {

    @Query("SELECT * FROM tasks ORDER BY deadline IS NULL, deadline ASC, created_at DESC")
    fun observeAll(): Flow<List<TaskEntity>>

    @Query("SELECT * FROM tasks WHERE status = :status ORDER BY deadline IS NULL, deadline ASC")
    fun observeByStatus(status: String): Flow<List<TaskEntity>>

    @Query("SELECT * FROM tasks WHERE id = :id")
    fun observeById(id: String): Flow<TaskEntity?>

    @Transaction
    @Query("SELECT * FROM tasks ORDER BY deadline IS NULL, deadline ASC, created_at DESC")
    fun observeAllWithAssignees(): Flow<List<TaskWithAssignees>>

    @Transaction
    @Query("SELECT * FROM tasks WHERE id = :id")
    fun observeByIdWithAssignees(id: String): Flow<TaskWithAssignees?>

    @Query("SELECT * FROM task_assignees WHERE task_id = :taskId")
    fun observeAssigneesForTask(taskId: String): Flow<List<TaskAssigneeEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertTasks(tasks: List<TaskEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAssignees(assignees: List<TaskAssigneeEntity>)

    @Query("DELETE FROM task_assignees WHERE task_id = :taskId")
    suspend fun deleteAssigneesForTask(taskId: String)

    @Query("DELETE FROM tasks WHERE id = :id")
    suspend fun deleteTask(id: String)

    @Query("DELETE FROM tasks")
    suspend fun clearTasks()

    /**
     * Upsert a task and replace its assignee list atomically — Room's
     * @Transaction guarantees observers don't catch a half-written aggregate.
     */
    @Transaction
    suspend fun upsertTaskWithAssignees(task: TaskEntity, assignees: List<TaskAssigneeEntity>) {
        upsertTasks(listOf(task))
        deleteAssigneesForTask(task.id)
        if (assignees.isNotEmpty()) upsertAssignees(assignees)
    }
}
