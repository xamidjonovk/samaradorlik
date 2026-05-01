package uz.hokimiyat.core.data.repository

import com.google.common.truth.Truth.assertThat
import io.mockk.coEvery
import io.mockk.mockk
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import org.junit.Test
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.database.dao.TaskDao
import uz.hokimiyat.core.network.api.TaskAncestorDto
import uz.hokimiyat.core.network.api.TaskApi
import uz.hokimiyat.core.network.api.TaskChildDto
import uz.hokimiyat.core.network.api.TaskDescendantDto

/**
 * projects-rl1p — verifies the hierarchical pass-throughs added to
 * `TaskRepository`. Repository purposefully does NOT cache children/ancestors
 * (the tree shape changes whenever a sub-task is created); these tests pin
 * that contract.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class TaskRepositoryHierarchyTest {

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
        val repo = TaskRepository(api, dao)

        val result = repo.children(parentId)

        assertThat(result).isInstanceOf(Result.Success::class.java)
        assertThat((result as Result.Success).data).containsExactly(sampleChild)
    }

    @Test
    fun `ancestors pass-through returns API list verbatim`() = runTest {
        val api: TaskApi = mockk()
        coEvery { api.ancestors(childId) } returns listOf(sampleAncestor)
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao)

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
        val repo = TaskRepository(api, dao)

        val result = repo.descendants(parentId)

        assertThat(result).isInstanceOf(Result.Success::class.java)
        assertThat((result as Result.Success).data).containsExactly(descendant)
    }

    @Test
    fun `children failure is wrapped in Result Failure`() = runTest {
        val api: TaskApi = mockk()
        coEvery { api.children(parentId) } throws RuntimeException("offline")
        val dao: TaskDao = mockk(relaxed = true)
        val repo = TaskRepository(api, dao)

        val result = repo.children(parentId)

        assertThat(result).isInstanceOf(Result.Failure::class.java)
    }
}
