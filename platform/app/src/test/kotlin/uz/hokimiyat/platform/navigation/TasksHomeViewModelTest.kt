package uz.hokimiyat.platform.navigation

import app.cash.turbine.test
import com.google.common.truth.Truth.assertThat
import io.mockk.every
import io.mockk.mockk
import java.time.Instant
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Before
import org.junit.Test
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.database.entity.TaskAssigneeEntity
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees

/**
 * projects-l8er.2 — verify the Task List sub-tab badge counts only inbound
 * "fresh" work for the viewer (assigned to me, not created by me, status in
 * {created, assigned}). Tasks I created or already started must not bump the
 * badge.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class TasksHomeViewModelTest {

    @Before
    fun setup() {
        Dispatchers.setMain(UnconfinedTestDispatcher())
    }

    @After
    fun teardown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `badge counts inbound assigned-or-created tasks for viewer`() = runTest {
        val viewerId = "user-a"
        val tasks = listOf(
            inbound(id = "1", status = "created", viewerId = viewerId),
            inbound(id = "2", status = "assigned", viewerId = viewerId),
            inbound(id = "3", status = "in_progress", viewerId = viewerId), // already started
            outgoing(id = "4", status = "assigned", creatorId = viewerId), // I created it
            unrelated(id = "5", status = "assigned"), // not for me
        )

        val taskRepo: TaskRepository = mockk()
        val authRepo: AuthRepository = mockk()
        every { taskRepo.observeAllWithAssignees() } returns flowOf(Result.Success(tasks))
        every { authRepo.userIdFlow } returns MutableStateFlow(viewerId)

        val vm = TasksHomeViewModel(taskRepo, authRepo)

        vm.newTaskListBadge.test {
            // Drop the eager initialValue (0) and any transient pre-userId emit.
            var latest = awaitItem()
            while (latest != 2 && latest == 0) {
                latest = awaitItem()
            }
            assertThat(latest).isEqualTo(2)
            cancelAndIgnoreRemainingEvents()
        }
    }

    @Test
    fun `badge is zero before viewer id resolves`() = runTest {
        val taskRepo: TaskRepository = mockk()
        val authRepo: AuthRepository = mockk()
        every { taskRepo.observeAllWithAssignees() } returns
            flowOf(Result.Success(listOf(inbound("1", "created", "user-a"))))
        every { authRepo.userIdFlow } returns MutableStateFlow(null)

        val vm = TasksHomeViewModel(taskRepo, authRepo)

        vm.newTaskListBadge.test {
            assertThat(awaitItem()).isEqualTo(0)
            cancelAndIgnoreRemainingEvents()
        }
    }

    private fun inbound(id: String, status: String, viewerId: String) = TaskWithAssignees(
        task = task(id = id, status = status, creatorId = "someone-else"),
        assignees = listOf(assignee(id, viewerId)),
    )

    private fun outgoing(id: String, status: String, creatorId: String) = TaskWithAssignees(
        task = task(id = id, status = status, creatorId = creatorId),
        assignees = listOf(assignee(id, creatorId)),
    )

    private fun unrelated(id: String, status: String) = TaskWithAssignees(
        task = task(id = id, status = status, creatorId = "creator-x"),
        assignees = listOf(assignee(id, "stranger")),
    )

    private fun task(id: String, status: String, creatorId: String) = TaskEntity(
        id = id,
        title = id,
        description = null,
        type = "task",
        priority = "medium",
        status = status,
        creatorId = creatorId,
        departmentId = null,
        deadline = null,
        tags = emptyList(),
        totalPausedMinutes = 0,
        overdueReason = null,
        completedAt = null,
        createdAt = Instant.EPOCH,
        updatedAt = Instant.EPOCH,
        activeBlockerCount = 0,
        activeFlags = emptyList(),
        parentTaskId = null,
        cachedAt = Instant.EPOCH,
    )

    private fun assignee(taskId: String, userId: String) = TaskAssigneeEntity(
        taskId = taskId,
        userId = userId,
        fullName = userId,
        email = "$userId@x.uz",
        isResponsible = true,
        status = "assigned",
        completedAt = null,
        notificationOutcome = null,
        notificationAt = null,
        notificationSkipReason = null,
    )
}
