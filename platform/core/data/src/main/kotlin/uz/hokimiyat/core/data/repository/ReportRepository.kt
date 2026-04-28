package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.ReportApi
import uz.hokimiyat.core.network.api.ReportSummaryDto

/**
 * Reports are derived server-side and not cached — a freshness window of "this
 * request" is more useful than a stale Room snapshot for analytics views.
 * Future caching (e.g. last-summary-per-range) can layer on without changing
 * the public surface.
 */
@Singleton
class ReportRepository @Inject constructor(
    private val reportApi: ReportApi,
) {

    suspend fun summary(
        from: String,
        to: String,
        departmentId: String? = null,
    ): Result<ReportSummaryDto> = resultOf {
        reportApi.summary(from = from, to = to, departmentId = departmentId)
    }
}
