package uz.hokimiyat.core.data.repository

import android.content.Context
import com.google.common.truth.Truth.assertThat
import io.mockk.coEvery
import io.mockk.every
import io.mockk.mockk
import java.io.File
import kotlinx.coroutines.test.runTest
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.After
import org.junit.Before
import org.junit.Test
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.database.dao.TaskDao
import uz.hokimiyat.core.network.api.TaskApi

/**
 * projects-3dz9 — pins the streaming attachment-download path. The integration
 * lives in TaskRepository.downloadAttachment which mirrors
 * ReportRepository.downloadXlsx: stream the [okhttp3.ResponseBody] straight
 * into context.cacheDir so the heap stays flat regardless of attachment size.
 *
 * Sandboxed unit test gives pre-build confidence the bytes land on disk and
 * the filename pattern (`<fileId>-<safe filename>` under
 * `attachments/<taskId>/`) stays stable for the FileProvider authority that
 * grants the system viewer a scoped read URI.
 */
class TaskRepositoryDownloadTest {

    private lateinit var cacheDir: File

    @Before
    fun setUp() {
        cacheDir = createTempDir(prefix = "tasks-test")
    }

    @After
    fun tearDown() {
        cacheDir.deleteRecursively()
    }

    @Test
    fun `downloadAttachment streams bytes to cacheDir under attachments-taskId`() = runTest {
        val payload = ByteArray(64 * 1024) { (it and 0xff).toByte() }
        val api: TaskApi = mockk()
        coEvery { api.downloadFile("task-1", "file-9") } returns
            payload.toResponseBody("application/pdf".toMediaType())
        val dao: TaskDao = mockk(relaxed = true)
        val context: Context = mockk()
        every { context.getCacheDir() } returns cacheDir
        val repo = TaskRepository(api, dao, context)

        val result = repo.downloadAttachment(
            taskId = "task-1",
            fileId = "file-9",
            fileName = "report final.pdf",
        )

        assertThat(result).isInstanceOf(Result.Success::class.java)
        val file = (result as Result.Success).data
        assertThat(file.parentFile).isEqualTo(File(cacheDir, "attachments/task-1"))
        // Sanitised: spaces collapse to underscores so the filename survives
        // path-segment encoding when handed to a FileProvider URI.
        assertThat(file.name).isEqualTo("file-9-report_final.pdf")
        assertThat(file.readBytes()).isEqualTo(payload)
    }

    @Test
    fun `downloadAttachment surfaces failure as Result_Failure`() = runTest {
        val api: TaskApi = mockk()
        coEvery { api.downloadFile(any(), any()) } throws RuntimeException("boom")
        val dao: TaskDao = mockk(relaxed = true)
        val context: Context = mockk()
        every { context.getCacheDir() } returns cacheDir
        val repo = TaskRepository(api, dao, context)

        val result = repo.downloadAttachment(
            taskId = "task-1",
            fileId = "file-9",
            fileName = "x.pdf",
        )

        assertThat(result).isInstanceOf(Result.Failure::class.java)
    }
}
