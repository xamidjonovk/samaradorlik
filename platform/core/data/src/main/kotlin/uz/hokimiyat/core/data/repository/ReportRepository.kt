package uz.hokimiyat.core.data.repository

import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.KpiPayloadDto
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
    @ApplicationContext private val context: Context,
) {

    suspend fun summary(
        from: String,
        to: String,
        departmentId: String? = null,
    ): Result<ReportSummaryDto> = resultOf {
        reportApi.summary(from = from, to = to, departmentId = departmentId)
    }

    suspend fun kpi(
        from: String,
        to: String,
        departmentId: String? = null,
    ): Result<KpiPayloadDto> = resultOf {
        reportApi.kpi(from = from, to = to, departmentId = departmentId)
    }

    /**
     * Stream `/reports/kpi/export?format=xlsx` to `cacheDir/reports-<ts>.xlsx`
     * via OkHttp's `ResponseBody.byteStream()`. Heap stays flat — the body is
     * never fully buffered. Returned [File] is share-ready (FileProvider).
     */
    suspend fun downloadXlsx(
        from: String,
        to: String,
        departmentId: String? = null,
    ): Result<File> = resultOf {
        val body = reportApi.exportXlsx(from = from, to = to, departmentId = departmentId)
        val out = File(context.cacheDir, "reports-${System.currentTimeMillis()}.xlsx")
        body.use { rb ->
            rb.byteStream().use { input ->
                out.outputStream().use { output -> input.copyTo(output, bufferSize = COPY_BUFFER) }
            }
        }
        out
    }

    private companion object {
        const val COPY_BUFFER = 64 * 1024
    }
}
