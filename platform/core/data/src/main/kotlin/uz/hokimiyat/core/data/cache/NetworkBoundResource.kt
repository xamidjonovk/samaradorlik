package uz.hokimiyat.core.data.cache

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import uz.hokimiyat.core.common.error.toAppError
import uz.hokimiyat.core.common.result.Result

/**
 * Cache-then-network policy adapted from Google's Architecture Components
 * sample, ported to coroutine Flow.
 *
 * Emission order:
 *   1. Current cache snapshot (skipped when [shouldFetch] returns true and the
 *      cache is empty — UI sees a single Failure or first network result).
 *   2. If [shouldFetch] approves, fetch + persist; on failure emit
 *      [Result.Failure] but keep streaming the (stale) cache underneath.
 *   3. Subsequent cache mutations (Room invalidation, WS push writes) flow
 *      through as [Result.Success].
 *
 * Repositories should subclass anonymously inside their observe* methods —
 * the type parameters are intentionally small so each call site picks its
 * own DB / API shape (e.g. `List<TaskEntity>` vs `List<TaskDto>`).
 */
abstract class NetworkBoundResource<DB, API> {

    fun asFlow(): Flow<Result<DB>> = flow {
        val cached = loadFromDb().first()
        if (!shouldFetch(cached)) {
            emitAll(loadFromDb().map { Result.Success(it) })
            return@flow
        }
        emit(Result.Success(cached))
        try {
            saveNetworkResult(fetchFromNetwork())
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            emit(Result.Failure(t.toAppError()))
        }
        emitAll(loadFromDb().map { Result.Success(it) })
    }

    /** Hot stream of the cached projection. Must terminate Room observers when cancelled. */
    protected abstract fun loadFromDb(): Flow<DB>

    /** Single-shot remote read. Throws on transport / HTTP error — caller maps to [Result.Failure]. */
    protected abstract suspend fun fetchFromNetwork(): API

    /** Persist [api] into the local cache. Use Room's @Transaction for multi-table aggregates. */
    protected abstract suspend fun saveNetworkResult(api: API)

    /**
     * Called with the current cache snapshot to decide whether to hit the
     * network. Default is "always refetch" — repos that have a freshness
     * column (`cached_at`) override this for stale-while-revalidate.
     */
    protected open fun shouldFetch(cached: DB): Boolean = true
}
