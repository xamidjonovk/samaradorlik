package uz.hokimiyat.core.data.repository.dashboard

import com.google.common.truth.Truth.assertThat
import java.time.Duration
import java.time.Instant
import org.junit.Test
import uz.hokimiyat.core.database.entity.TaskAssigneeEntity
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees

class DashboardAggregatorTest {

    private val now: Instant = Instant.parse("2026-04-28T12:00:00Z")

    @Test
    fun `empty input returns Empty summary`() {
        val summary = DashboardAggregator.aggregate(emptyList(), now)
        assertThat(summary).isEqualTo(DashboardSummary.Empty)
    }

    @Test
    fun `KPIs match mobile dashboard formulas`() {
        val rows = listOf(
            task(id = "t1", status = "in_progress", priority = "high", deadline = now.plusH(2)),
            task(id = "t2", status = "in_progress", priority = "medium", deadline = now.plusH(5)),
            // Overdue is derived: past deadline + status != completed (TASK_FLOW.md §2.1).
            task(id = "t3", status = "in_progress", priority = "high", deadline = now.minusH(3)),
            task(
                id = "t4",
                status = "completed",
                priority = "low",
                deadline = now.minusH(50),
                completedAt = now.minusH(40),
            ),
            task(
                id = "t5",
                status = "archived",
                priority = "low",
                deadline = null,
                completedAt = now.minusH(72),
            ),
            // Blocker count rides on TaskFlag.Blocked (§2.2), not status.
            task(
                id = "t6",
                status = "in_progress",
                priority = "medium",
                deadline = now.plusH(8),
                activeFlags = listOf("blocked"),
            ),
        )

        val s = DashboardAggregator.aggregate(rows, now)

        assertThat(s.total).isEqualTo(6)
        // t1, t2, t3, t6 are all in_progress under the new fixtures.
        assertThat(s.inProgress).isEqualTo(4)
        assertThat(s.overdue).isEqualTo(1)
        // done = tasks with non-null completedAt (per mobile logic) — that's t4 + t5.
        assertThat(s.done).isEqualTo(2)
        assertThat(s.blocker).isEqualTo(1)
        // round(2 / 6 * 100) = 33
        assertThat(s.completionRate).isEqualTo(33)
    }

    @Test
    fun `completionRate is zero when total is zero`() {
        val summary = DashboardAggregator.aggregate(emptyList(), now)
        assertThat(summary.completionRate).isEqualTo(0)
    }

    @Test
    fun `statusDistribution is sorted desc by count and excludes zero buckets`() {
        val rows = listOf(
            task(id = "a", status = "in_progress"),
            task(id = "b", status = "in_progress"),
            task(id = "c", status = "in_progress"),
            task(id = "d", status = "in_review"),
            task(id = "e", status = "in_review"),
            task(id = "f", status = "completed"),
        )

        val s = DashboardAggregator.aggregate(rows, now)

        assertThat(s.statusDistribution).containsExactly(
            StatusBucket("in_progress", 3),
            StatusBucket("in_review", 2),
            StatusBucket("completed", 1),
        ).inOrder()
    }

    @Test
    fun `urgent list contains only deadlines within next 24h, excluding completed`() {
        val rows = listOf(
            // Strict half-open window: > now AND <= now+24h.
            task(id = "before-now", status = "in_progress", deadline = now.minusH(1)),
            task(id = "at-now", status = "in_progress", deadline = now),
            task(id = "in-2h", status = "in_progress", deadline = now.plusH(2)),
            task(id = "in-23h", status = "in_progress", deadline = now.plusH(23)),
            task(id = "in-24h", status = "in_progress", deadline = now.plusH(24)),
            task(id = "in-25h", status = "in_progress", deadline = now.plusH(25)),
            task(
                id = "done-soon",
                status = "completed",
                deadline = now.plusH(1),
                completedAt = now.minusH(1),
            ),
        )

        val s = DashboardAggregator.aggregate(rows, now)

        // in-24h is excluded — both bounds are strict (matches mobile's
        // `ms > 0 && ms < 24h`).
        assertThat(s.urgent.map(DashboardTaskRow::id))
            .containsExactly("in-2h", "in-23h")
            .inOrder()
    }

    @Test
    fun `urgent list is capped at 5 entries`() {
        val rows = (1..8).map { i ->
            task(id = "u$i", status = "in_progress", deadline = now.plusH(i.toLong()))
        }

        val s = DashboardAggregator.aggregate(rows, now)

        assertThat(s.urgent).hasSize(5)
        assertThat(s.urgent.map(DashboardTaskRow::id))
            .containsExactly("u1", "u2", "u3", "u4", "u5")
            .inOrder()
    }

    @Test
    fun `overdue list derives from past deadline, excludes completed, sorts asc, caps at 5`() {
        val rows = (1..7).map { i ->
            task(id = "o$i", status = "in_progress", deadline = now.minusH(i.toLong()))
        } + listOf(
            // Completed tasks past their deadline are not overdue.
            task(
                id = "completed",
                status = "completed",
                deadline = now.minusH(99),
                completedAt = now.minusH(50),
            ),
            // Null deadline can't be overdue.
            task(id = "no-deadline", status = "in_progress", deadline = null),
        )

        val s = DashboardAggregator.aggregate(rows, now)

        assertThat(s.overdueList).hasSize(5)
        // earliest deadline (now - 7h) first.
        assertThat(s.overdueList.first().id).isEqualTo("o7")
        assertThat(s.overdueList.last().id).isEqualTo("o3")
        assertThat(s.overdueList.map(DashboardTaskRow::id)).doesNotContain("completed")
        assertThat(s.overdueList.map(DashboardTaskRow::id)).doesNotContain("no-deadline")
    }

    @Test
    fun `dashboard rows carry primary assignee and joined names`() {
        val rows = listOf(
            task(
                id = "with-people",
                status = "in_progress",
                deadline = now.plusH(1),
                assignees = listOf("Alice", "Bob", "Carol"),
            ),
            task(
                id = "no-people",
                status = "in_progress",
                deadline = now.plusH(2),
                assignees = emptyList(),
            ),
        )

        val s = DashboardAggregator.aggregate(rows, now)

        val withPeople = s.urgent.first { it.id == "with-people" }
        assertThat(withPeople.primaryAssigneeName).isEqualTo("Alice")
        assertThat(withPeople.assigneeNamesJoined).isEqualTo("Alice, Bob, Carol")

        val noPeople = s.urgent.first { it.id == "no-people" }
        assertThat(noPeople.primaryAssigneeName).isNull()
        assertThat(noPeople.assigneeNamesJoined).isEmpty()
    }

    private fun task(
        id: String,
        status: String,
        priority: String = "medium",
        deadline: Instant? = null,
        completedAt: Instant? = null,
        assignees: List<String> = emptyList(),
        activeFlags: List<String> = emptyList(),
    ): TaskWithAssignees {
        val task = TaskEntity(
            id = id,
            title = "task $id",
            description = null,
            type = "regular",
            priority = priority,
            status = status,
            creatorId = "u-creator",
            departmentId = null,
            deadline = deadline,
            tags = emptyList(),
            totalPausedMinutes = 0,
            overdueReason = null,
            completedAt = completedAt,
            createdAt = Instant.EPOCH,
            updatedAt = Instant.EPOCH,
            activeBlockerCount = 0,
            activeFlags = activeFlags,
            cachedAt = Instant.EPOCH,
        )
        val assigneeRows = assignees.mapIndexed { index, name ->
            TaskAssigneeEntity(
                taskId = id,
                userId = "u$index",
                fullName = name,
                email = "$name@example.org",
                isResponsible = index == 0,
                status = "active",
                completedAt = null,
                notificationOutcome = null,
                notificationAt = null,
                notificationSkipReason = null,
            )
        }
        return TaskWithAssignees(task = task, assignees = assigneeRows)
    }

    private fun Instant.plusH(h: Long): Instant = plus(Duration.ofHours(h))
    private fun Instant.minusH(h: Long): Instant = minus(Duration.ofHours(h))
}
