package uz.hokimiyat.core.data.repository.dashboard

import app.cash.turbine.test
import com.google.common.truth.Truth.assertThat
import io.mockk.every
import io.mockk.mockk
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.test.runTest
import org.junit.Test
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.database.entity.TaskAssigneeEntity
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees

/**
 * P6.1 — verify the repo wires TaskRepository.observeAllWithAssignees into
 * the pure aggregator. Aggregation correctness is covered by
 * [DashboardAggregatorTest]; this test only checks the wiring + the
 * Result.Failure passthrough.
 */
class DashboardRepositoryTest {

    private val now: Instant = Instant.parse("2026-04-28T12:00:00Z")

    @Test
    fun `success result maps task list to DashboardSummary via aggregator`() = runTest {
        val rows = listOf(
            row("a", status = "in_progress", deadline = now.plus(Duration.ofHours(2))),
            // Overdue is derived from past deadline + status != completed (TASK_FLOW.md §2.1).
            row("b", status = "in_progress", deadline = now.minus(Duration.ofHours(1))),
        )
        val taskRepository: TaskRepository = mockk {
            every { observeAllWithAssignees() } returns flowOf(Result.Success(rows))
        }
        val repo = DashboardRepository(taskRepository)

        repo.observeSummary { now }.test {
            val item = awaitItem()
            assertThat(item).isInstanceOf(Result.Success::class.java)
            val summary = (item as Result.Success).data
            assertThat(summary.total).isEqualTo(2)
            assertThat(summary.inProgress).isEqualTo(2)
            assertThat(summary.overdue).isEqualTo(1)
            assertThat(summary.urgent.map(DashboardTaskRow::id)).containsExactly("a")
            awaitComplete()
        }
    }

    @Test
    fun `failure result is forwarded unchanged`() = runTest {
        val failure = Result.Failure(AppError.Unknown(message = "boom"))
        val taskRepository: TaskRepository = mockk {
            every { observeAllWithAssignees() } returns flowOf(failure)
        }
        val repo = DashboardRepository(taskRepository)

        repo.observeSummary { now }.test {
            assertThat(awaitItem()).isEqualTo(failure)
            awaitComplete()
        }
    }

    private fun row(id: String, status: String, deadline: Instant?): TaskWithAssignees {
        val task = TaskEntity(
            id = id,
            title = id,
            description = null,
            type = "regular",
            priority = "medium",
            status = status,
            creatorId = "u",
            departmentId = null,
            deadline = deadline,
            tags = emptyList(),
            totalPausedMinutes = 0,
            overdueReason = null,
            completedAt = null,
            createdAt = Instant.EPOCH,
            updatedAt = Instant.EPOCH,
            activeBlockerCount = 0,
            activeFlags = emptyList(),
            cachedAt = Instant.EPOCH,
        )
        return TaskWithAssignees(task = task, assignees = emptyList<TaskAssigneeEntity>())
    }
}
