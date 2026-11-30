package uz.hokimiyat.core.data.repository

import android.content.Context
import com.google.common.truth.Truth.assertThat
import io.mockk.coEvery
import io.mockk.every
import io.mockk.mockk
import java.io.File
import kotlinx.coroutines.test.runTest
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.After
import org.junit.Before
import org.junit.Test
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.network.api.ReportApi

/**
 * P8.1 — covers the streaming xlsx download path. We can't run gradle here
 * (sandboxed), so a unit test that exercises [ReportRepository.downloadXlsx]
 * against a fake [ResponseBody] gives us pre-build confidence the bytes land
 * in cacheDir and the filename pattern stays `reports-<ts>.xlsx`.
 */
class ReportRepositoryTest {

    private lateinit var cacheDir: File

    @Before
    fun setUp() {
        cacheDir = createTempDir(prefix = "reports-test")
    }

    @After
    fun tearDown() {
        cacheDir.deleteRecursively()
    }

    @Test
    fun `downloadXlsx streams bytes to cacheDir with reports- prefix`() = runTest {
        val payload = ByteArray(128 * 1024) { (it and 0xff).toByte() }
        val api: ReportApi = mockk()
        coEvery { api.exportXlsx(any(), any(), any(), any()) } returns
            payload.toResponseBody("application/octet-stream".toMediaType())
        val context: Context = mockk()
        every { context.getCacheDir() } returns cacheDir
        val repo = ReportRepository(reportApi = api, context = context)

        val result = repo.downloadXlsx(from = "2026-04-01", to = "2026-04-28")

        assertThat(result).isInstanceOf(Result.Success::class.java)
        val file = (result as Result.Success).data
        assertThat(file.parentFile).isEqualTo(cacheDir)
        assertThat(file.name).startsWith("reports-")
        assertThat(file.name).endsWith(".xlsx")
        assertThat(file.readBytes()).isEqualTo(payload)
    }

    @Test
    fun `downloadXlsx surfaces failure as Result_Failure`() = runTest {
        val api: ReportApi = mockk()
        coEvery { api.exportXlsx(any(), any(), any(), any()) } throws RuntimeException("boom")
        val context: Context = mockk()
        every { context.getCacheDir() } returns cacheDir
        val repo = ReportRepository(reportApi = api, context = context)

        val result = repo.downloadXlsx(from = "2026-04-01", to = "2026-04-28")

        assertThat(result).isInstanceOf(Result.Failure::class.java)
    }
}
