package uz.hokimiyat.core.data.cache

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.channelFlow
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import timber.log.Timber
import uz.hokimiyat.core.common.error.toAppError
import uz.hokimiyat.core.common.result.Result

/**
 * Stale-while-revalidate (SWR) cache policy, aligned with the mobile
 * `useQuery` + persisted-cache behaviour from
 * `mobile/src/lib/queryClient.ts`.
 *
 * Lifecycle on subscription:
 *   1. Emit `Result.Success(<cached>)` immediately — null on a cold cache.
 *   2. Subscribe a continuous DB observer for live updates *and* kick off a
 *      single network fetch — both run concurrently. A WS-driven DAO write
 *      (P10.2), another tab's pull-to-refresh, or any other concurrent
 *      mutator that lands during the fetch flows straight through the DB
 *      observer; the collector never has to wait for the fetch to land
 *      before it sees live updates.
 *   3. On fetch success, [saveNetworkResult] writes through Room and the
 *      DB observer re-emits the fresh row.
 *   4. On fetch failure, log + emit a single `Result.Failure` but leave
 *      the DB observer running so any later mutation still streams.
 *
 * Repositories subclass this anonymously inside their observe* methods —
 * the type parameters are intentionally small so each call site picks its
 * own DB / API shape (e.g. `List<TaskEntity>` vs `List<TaskDto>`).
 */
abstract class NetworkBoundResource<DB, API> {

    fun asFlow(): Flow<Result<DB>> = channelFlow {
        val cached = loadFromDb().first()

        if (!shouldFetch(cached)) {
            // Cache is fresh enough — no fetch, just stream DB indefinitely.
            // Hot Room flows never complete, so this collect parks the
            // channel until the collector cancels.
            loadFromDb().collect { send(Result.Success(it)) }
            return@channelFlow
        }

        send(Result.Success(cached))

        // Live observer for subsequent invalidations. We delay starting the
        // fetch until [observerReady] fires so the observer is guaranteed
        // to receive the post-fetch Room mutation rather than racing with
        // its initial replay (which we already emitted as Success(cached)
        // above).
        val observerReady = CompletableDeferred<Unit>()
        val cacheJob = launch {
            var seenInitial = false
            loadFromDb().collect { snapshot ->
                if (!seenInitial) {
                    seenInitial = true
                    observerReady.complete(Unit)
                    return@collect
                }
                send(Result.Success(snapshot))
            }
        }
        observerReady.await()

        try {
            saveNetworkResult(fetchFromNetwork())
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            Timber.tag(TAG).w(t, "fetchFromNetwork failed; serving stale cache")
            send(Result.Failure(t.toAppError()))
        }

        // Keep streaming until the collector cancels. The fetch is one-shot;
        // staying live is what makes this SWR rather than fetch-once.
        cacheJob.join()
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
     * column (`cached_at`) override this to suppress redundant fetches
     * within a stale window.
     */
    protected open fun shouldFetch(cached: DB): Boolean = true

    private companion object {
        const val TAG = "Repo"
    }
}
