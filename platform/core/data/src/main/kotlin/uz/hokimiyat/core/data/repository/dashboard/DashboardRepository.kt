package uz.hokimiyat.core.data.repository.dashboard

import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.map as mapResult
import uz.hokimiyat.core.data.repository.TaskRepository

/**
 * Dashboard KPI surface. Mirrors `mobile/app/dashboard.tsx`: derives the
 * aggregates directly from the cached task list rather than calling a
 * dedicated `/dashboard/summary` endpoint, so a P10.2 WS task event already
 * invalidates the dashboard via the same Room flow.
 *
 * The original P6.1 spec mentioned a "DataStore short-lived (60s)" cache;
 * because the source flow is already SWR-cached in Room (P11.2), an extra
 * caching layer would just smear the freshness signal across two stores.
 *
 * `Instant.now()` is captured per-emission so the urgent-24h window slides
 * forward as time passes; that matches mobile's `useMemo([tasks])` which
 * recomputes when tasks change but would also pick up a re-render from
 * surrounding state.
 */
@Singleton
class DashboardRepository @Inject constructor(
    private val taskRepository: TaskRepository,
) {

    fun observeSummary(): Flow<Result<DashboardSummary>> =
        taskRepository.observeAllWithAssignees()
            .map { result ->
                result.mapResult { rows -> DashboardAggregator.aggregate(rows, Instant.now()) }
            }

    /**
     * Test-friendly variant — accepts an explicit [now] so the urgent
     * window is deterministic.
     */
    internal fun observeSummary(now: () -> Instant): Flow<Result<DashboardSummary>> =
        taskRepository.observeAllWithAssignees()
            .map { result ->
                result.mapResult { rows -> DashboardAggregator.aggregate(rows, now()) }
            }
}
