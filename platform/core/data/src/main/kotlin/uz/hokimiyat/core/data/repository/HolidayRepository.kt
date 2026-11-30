package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.data.cache.NetworkBoundResource
import uz.hokimiyat.core.data.mapper.toEntity
import uz.hokimiyat.core.database.dao.HolidayDao
import uz.hokimiyat.core.database.entity.HolidayEntity
import uz.hokimiyat.core.network.api.HolidayApi

/**
 * Cache-then-network access to the resolved holiday list. Backend already
 * merges org-wide entries with department overrides — the client just keys
 * the cache by [deptId] (null = global) and replaces that scope wholesale on
 * each refresh, so removed holidays disappear instead of lingering in Room.
 */
@Singleton
class HolidayRepository @Inject constructor(
    private val holidayApi: HolidayApi,
    private val holidayDao: HolidayDao,
) {

    fun observeForDepartment(deptId: String?): Flow<Result<List<HolidayEntity>>> =
        object : NetworkBoundResource<List<HolidayEntity>, List<HolidayEntity>>() {
            override fun loadFromDb(): Flow<List<HolidayEntity>> =
                holidayDao.observeForDepartment(deptId)

            override suspend fun fetchFromNetwork(): List<HolidayEntity> =
                holidayApi.list(deptId).map { it.toEntity(deptId) }

            override suspend fun saveNetworkResult(api: List<HolidayEntity>) {
                holidayDao.replaceForDepartment(deptId, api)
            }
        }.asFlow()

    suspend fun refresh(deptId: String?): Result<Unit> = resultOf {
        val rows = holidayApi.list(deptId).map { it.toEntity(deptId) }
        holidayDao.replaceForDepartment(deptId, rows)
    }
}
