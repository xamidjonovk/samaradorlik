package uz.hokimiyat.core.data.repository

import android.content.Context
import com.google.common.truth.Truth.assertThat
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import io.mockk.slot
import java.io.File
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import okhttp3.MultipartBody
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.database.dao.TaskDao
import uz.hokimiyat.core.network.api.TaskAncestorDto
import uz.hokimiyat.core.network.api.TaskApi
import uz.hokimiyat.core.network.api.TaskChildDto
import uz.hokimiyat.core.network.api.TaskDescendantDto
import uz.hokimiyat.core.network.api.TaskDto
import uz.hokimiyat.core.network.api.TaskFileDto
import uz.hokimiyat.core.network.api.TaskStatusUpdateBody

/**
 * projects-rl1p — verifies the hierarchical pass-throughs added to
 * `TaskRepository`. Repository purposefully does NOT cache children/ancestors
 * (the tree shape changes whenever a sub-task is created); these tests pin
 * that contract.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class TaskRepositoryHierarchyTest {

    @get:Rule val tmp = TemporaryFolder()

    private val context: Context get() = mockk<Context>().apply {
        every { cacheDir } returns tmp.root
    }

    private val parentId = "11111111-1111-1111-1111-111111111111"
    private val childId = "22222222-2222-2222-2222-222222222222"

    private val sampleChild = TaskChildDto(
        id = childId,
        title = "Sub task",
        status = "in_progress",
        creatorId = parentId,
        deadline = "2026-05-10T12:00:00Z",
        assigneeIds = listOf("aaa"),
    )

    private val sampleAncestor = TaskAncestorDto(
        id = parentId,
        title = "Root",
        status = "in_progress",
        creatorId = "creator-1",
        deadline = "2026-06-01T12:00:00Z",
    )

    @Test
    fun `children pass-through returns API list verbatim`() = runTest {
        val api: TaskApi = mockk()
        coEvery { api.children(parentId) } returns listOf(sampleChild)
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao, context)

        val result = repo.children(parentId)

        assertThat(result).isInstanceOf(Result.Success::class.java)
        assertThat((result as Result.Success).data).containsExactly(sampleChild)
    }

    @Test
    fun `ancestors pass-through returns API list verbatim`() = runTest {
        val api: TaskApi = mockk()
        coEvery { api.ancestors(childId) } returns listOf(sampleAncestor)
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao, context)

        val result = repo.ancestors(childId)

        assertThat(result).isInstanceOf(Result.Success::class.java)
        assertThat((result as Result.Success).data).containsExactly(sampleAncestor)
    }

    @Test
    fun `descendants pass-through returns API list verbatim`() = runTest {
        // projects-r4x6: repo forwards the recursive subtree without caching
        // — the tree shape changes whenever a sub-task is added or moved.
        val descendant = TaskDescendantDto(
            id = childId,
            title = "Sub",
            status = "in_progress",
            creatorId = "creator-1",
            parentTaskId = parentId,
            deadline = null,
            assigneeIds = emptyList(),
        )
        val api: TaskApi = mockk()
        coEvery { api.descendants(parentId) } returns listOf(descendant)
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao, context)

        val result = repo.descendants(parentId)

        assertThat(result).isInstanceOf(Result.Success::class.java)
        assertThat((result as Result.Success).data).containsExactly(descendant)
    }

    @Test
    fun `children failure is wrapped in Result Failure`() = runTest {
        val api: TaskApi = mockk()
        coEvery { api.children(parentId) } throws RuntimeException("offline")
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao, context)

        val result = repo.children(parentId)

        assertThat(result).isInstanceOf(Result.Failure::class.java)
    }

    @Test
    fun `uploadFile builds multipart with filename + content type`() = runTest {
        // projects-f9cv.3 — repo wraps the bytes in a Retrofit MultipartBody.Part
        // tagged "file" with the supplied filename + MIME so the backend's
        // FastAPI UploadFile decoder picks them up exactly as the executor
        // selected them. Pin the contract here.
        val api: TaskApi = mockk()
        val partSlot = slot<MultipartBody.Part>()
        val dto = TaskFileDto(
            id = "00000000-0000-0000-0000-000000000001",
            taskId = parentId,
            userId = "u1",
            filename = "report.pdf",
            sizeBytes = 4,
            contentType = "application/pdf",
            createdAt = "2026-05-01T00:00:00Z",
        )
        coEvery { api.uploadFile(parentId, capture(partSlot)) } returns dto
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao, context)

        val result = repo.uploadFile(
            taskId = parentId,
            fileName = "report.pdf",
            contentType = "application/pdf",
            bytes = byteArrayOf(1, 2, 3, 4),
        )

        assertThat(result).isInstanceOf(Result.Success::class.java)
        val captured = partSlot.captured
        val disposition = captured.headers?.get("Content-Disposition")
        assertThat(disposition).contains("name=\"file\"")
        assertThat(disposition).contains("filename=\"report.pdf\"")
        assertThat(captured.body.contentType()?.toString()).contains("application/pdf")
    }

    @Test
    fun `updateStatus carries no payload other than status and overdue reason`() = runTest {
        // projects-q7t9.1 — status transitions are now plain. Comment +
        // attachment_ids belong on the separate TaskResponse resource. Pin
        // the wire shape so reintroducing those fields would fail compile.
        val api: TaskApi = mockk()
        val bodySlot = slot<TaskStatusUpdateBody>()
        val returned = TaskDto(
            id = parentId,
            title = "x",
            type = "simple",
            priority = "medium",
            status = "in_review",
            creatorId = "u1",
            createdAt = "2026-05-01T00:00:00Z",
            updatedAt = "2026-05-01T00:00:00Z",
        )
        coEvery { api.updateStatus(parentId, capture(bodySlot)) } returns returned
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao, context)

        repo.updateStatus(id = parentId, wireStatus = "in_review")

        val body = bodySlot.captured
        assertThat(body.status).isEqualTo("in_review")
        assertThat(body.overdueReason).isNull()
        coVerify(exactly = 1) { api.updateStatus(parentId, any()) }
    }

    @Test
    fun `createResponse forwards comment and attachment ids`() = runTest {
        // projects-q7t9.1 — executor work response: optional comment + linked
        // attachment ids. Server requires task.status == IN_PROGRESS and
        // caller is an assignee; the wire shape is asserted here.
        val api: TaskApi = mockk()
        val bodySlot = slot<uz.hokimiyat.core.network.api.TaskResponseCreateBody>()
        val returned = uz.hokimiyat.core.network.api.TaskResponseDto(
            id = "00000000-0000-0000-0000-0000000000aa",
            taskId = parentId,
            authorId = "u1",
            comment = "Yakuniy hisobot biriktirildi",
            createdAt = "2026-05-02T00:00:00Z",
            files = emptyList(),
        )
        coEvery { api.createResponse(parentId, capture(bodySlot)) } returns returned
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao, context)

        repo.createResponse(
            taskId = parentId,
            comment = "Yakuniy hisobot biriktirildi",
            attachmentIds = listOf("a1", "a2"),
        )

        val body = bodySlot.captured
        assertThat(body.comment).isEqualTo("Yakuniy hisobot biriktirildi")
        assertThat(body.attachmentIds).containsExactly("a1", "a2").inOrder()
        coVerify(exactly = 1) { api.createResponse(parentId, any()) }
    }
}
