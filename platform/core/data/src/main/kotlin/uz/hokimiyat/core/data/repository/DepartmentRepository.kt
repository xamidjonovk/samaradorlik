package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.data.cache.NetworkBoundResource
import uz.hokimiyat.core.data.mapper.toEntity
import uz.hokimiyat.core.database.dao.DepartmentDao
import uz.hokimiyat.core.database.entity.DepartmentEntity
import uz.hokimiyat.core.network.api.DepartmentApi

@Singleton
class DepartmentRepository @Inject constructor(
    private val departmentApi: DepartmentApi,
    private val departmentDao: DepartmentDao,
) {

    fun observeAll(): Flow<Result<List<DepartmentEntity>>> =
        object : NetworkBoundResource<List<DepartmentEntity>, List<DepartmentEntity>>() {
            override fun loadFromDb(): Flow<List<DepartmentEntity>> = departmentDao.observeAll()

            override suspend fun fetchFromNetwork(): List<DepartmentEntity> =
                departmentApi.list().map { it.toEntity() }

            override suspend fun saveNetworkResult(api: List<DepartmentEntity>) {
                departmentDao.upsertAll(api)
            }
        }.asFlow()

    fun observeById(id: String): Flow<DepartmentEntity?> = departmentDao.observeById(id)

    suspend fun refresh(): Result<Unit> = resultOf {
        val depts = departmentApi.list().map { it.toEntity() }
        departmentDao.upsertAll(depts)
    }
}
