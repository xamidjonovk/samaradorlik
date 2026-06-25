package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.data.cache.NetworkBoundResource
import uz.hokimiyat.core.data.mapper.toEntity
import uz.hokimiyat.core.database.dao.WorkConfigDao
import uz.hokimiyat.core.database.entity.WorkConfigEntity
import uz.hokimiyat.core.network.api.WorkConfigApi

/**
 * Org-wide working schedule. One singleton row in Room — see
 * [WorkConfigEntity.SINGLETON_ID]. Mirrors the `workConfig` query in
 * `mobile/src/lib/queryClient.ts` PERSISTED_ROOT_KEYS: cache-on-success
 * so the calendar grid keeps rendering offline using the last seen
 * configuration instead of falling back to defaults each cold-start.
 *
 * Department-level overrides aren't cached here — they're a much smaller
 * surface (calendar overlap checks resolve them on the fly) and would
 * pollute the singleton table with N rows.
 */
@Singleton
class WorkConfigRepository @Inject constructor(
    private val workConfigApi: WorkConfigApi,
    private val workConfigDao: WorkConfigDao,
) {

    /**
     * Cache-then-network stream of the global working schedule. Emits the
     * cached row immediately (or null on first cold start), kicks off a
     * background fetch, and re-emits once the response is persisted.
     *
     * Failures don't drop the cached row — the calendar can keep shading
     * correctly while the next refresh window comes around.
     */
    fun observe(): Flow<Result<WorkConfigEntity?>> =
        object : NetworkBoundResource<WorkConfigEntity?, WorkConfigEntity>() {
            override fun loadFromDb(): Flow<WorkConfigEntity?> = workConfigDao.observe()

            override suspend fun fetchFromNetwork(): WorkConfigEntity =
                workConfigApi.get().toEntity()

            override suspend fun saveNetworkResult(api: WorkConfigEntity) {
                workConfigDao.upsert(api)
            }
        }.asFlow()

    /**
     * Single-shot refetch. Used on screen pull-to-refresh — the [observe]
     * stream re-emits automatically once Room is updated.
     */
    suspend fun refresh(): Result<Unit> = resultOf {
        workConfigDao.upsert(workConfigApi.get().toEntity())
    }
}
