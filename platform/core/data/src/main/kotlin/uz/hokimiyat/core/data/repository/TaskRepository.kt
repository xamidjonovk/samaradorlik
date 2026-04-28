package uz.hokimiyat.core.data.repository

import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.data.cache.NetworkBoundResource
import uz.hokimiyat.core.data.mapper.toEntity
import uz.hokimiyat.core.database.dao.TaskDao
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees
import uz.hokimiyat.core.network.api.TaskApi
import uz.hokimiyat.core.network.api.TaskDto

@Singleton
class TaskRepository @Inject constructor(
    private val taskApi: TaskApi,
    private val taskDao: TaskDao,
) {

    /**
     * Cache-then-network stream of all tasks. Subsequent emissions come from
     * Room as WebSocket pushes (projects-yjc.1.4) write through the same DAO.
     */
    fun observeAll(): Flow<Result<List<TaskEntity>>> =
        object : NetworkBoundResource<List<TaskEntity>, List<TaskDto>>() {
            override fun loadFromDb(): Flow<List<TaskEntity>> = taskDao.observeAll()

            override suspend fun fetchFromNetwork(): List<TaskDto> = taskApi.list()

            override suspend fun saveNetworkResult(api: List<TaskDto>) {
                val now = Instant.now()
                api.forEach { dto ->
                    taskDao.upsertTaskWithAssignees(
                        task = dto.toEntity(now),
                        assignees = dto.assignees.map { it.toEntity(dto.id) },
                    )
                }
            }
        }.asFlow()

    fun observeById(id: String): Flow<TaskEntity?> = taskDao.observeById(id)

    /**
     * Cache-then-network stream of tasks aggregated with their assignees.
     * Powers the list screen (P4.2) where each row renders avatar stack +
     * blocker pill alongside the task title.
     */
    fun observeAllWithAssignees(): Flow<Result<List<TaskWithAssignees>>> =
        object : NetworkBoundResource<List<TaskWithAssignees>, List<TaskDto>>() {
            override fun loadFromDb(): Flow<List<TaskWithAssignees>> =
                taskDao.observeAllWithAssignees()

            override suspend fun fetchFromNetwork(): List<TaskDto> = taskApi.list()

            override suspend fun saveNetworkResult(api: List<TaskDto>) {
                val now = Instant.now()
                api.forEach { dto ->
                    taskDao.upsertTaskWithAssignees(
                        task = dto.toEntity(now),
                        assignees = dto.assignees.map { it.toEntity(dto.id) },
                    )
                }
            }
        }.asFlow()

    suspend fun refresh(): Result<Unit> = resultOf {
        val now = Instant.now()
        val dtos = taskApi.list()
        dtos.forEach { dto ->
            taskDao.upsertTaskWithAssignees(
                task = dto.toEntity(now),
                assignees = dto.assignees.map { it.toEntity(dto.id) },
            )
        }
    }
}
