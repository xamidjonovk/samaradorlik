package uz.hokimiyat.core.data.repository.dashboard

import java.time.Duration
import java.time.Instant
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees

/**
 * Pure aggregator — turns a list of cached tasks into a [DashboardSummary].
 *
 * Lifted out of [DashboardRepository] so the KPI math is unit-testable
 * without Room or coroutines. Per TASK_FLOW.md §2.1 (projects-fsz), `overdue`
 * and `blocker` are no longer task-status values — overdue is derived from
 * deadline + status, blocked rides on TaskFlag (§2.2). Counts:
 *
 *   total           = tasks.length
 *   inProgress      = filter(status == "in_progress")
 *   overdue         = filter(deadline < now && status != "completed")
 *   done            = filter(completed_at != null)
 *   blocker         = filter("blocked" in activeFlags)
 *   completionRate  = round(done / total * 100), 0 when total == 0
 *   statusDistrib.  = group by status, sorted desc by count
 *   urgent          = deadline within (now, now + 24h], status != completed,
 *                     sorted asc by deadline, top 5
 *   overdueList     = deadline < now && status != completed,
 *                     sorted asc by deadline, top 5
 */
internal object DashboardAggregator {

    private const val URGENT_HORIZON_HOURS = 24L
    private const val URGENT_LIST_LIMIT = 5
    private const val OVERDUE_LIST_LIMIT = 5

    private const val WIRE_IN_PROGRESS = "in_progress"
    private const val WIRE_COMPLETED = "completed"
    // TaskFlag.Blocked.wire — duplicated here to keep core/data free of a
    // feature/tasks dep (TaskFlag lives in feature/tasks/domain).
    private const val WIRE_FLAG_BLOCKED = "blocked"

    fun aggregate(rows: List<TaskWithAssignees>, now: Instant): DashboardSummary {
        if (rows.isEmpty()) return DashboardSummary.Empty

        var inProgress = 0
        var overdue = 0
        var done = 0
        var blocker = 0
        val countsByStatus = HashMap<String, Int>()

        for (row in rows) {
            val task = row.task
            if (task.status == WIRE_IN_PROGRESS) inProgress++
            if (task.isOverdue(now)) overdue++
            if (WIRE_FLAG_BLOCKED in task.activeFlags) blocker++
            if (task.completedAt != null) done++
            countsByStatus.merge(task.status, 1, Int::plus)
        }

        val total = rows.size
        val completionRate = if (total > 0) Math.round(done * 100f / total) else 0

        val statusDistribution = countsByStatus.entries
            .filter { it.value > 0 }
            .map { (status, value) -> StatusBucket(status, value) }
            .sortedByDescending(StatusBucket::value)

        // Half-open window (now, now+24h) — matches mobile's
        // `ms > 0 && ms < 24h`, both bounds strict.
        val urgentCutoff = now.plus(Duration.ofHours(URGENT_HORIZON_HOURS))
        val urgent = rows.asSequence()
            .mapNotNull { row ->
                val deadline = row.task.deadline ?: return@mapNotNull null
                if (row.task.status == WIRE_COMPLETED) return@mapNotNull null
                if (!deadline.isAfter(now)) return@mapNotNull null
                if (!deadline.isBefore(urgentCutoff)) return@mapNotNull null
                row.toDashboardRow(deadline)
            }
            .sortedBy(DashboardTaskRow::deadline)
            .take(URGENT_LIST_LIMIT)
            .toList()

        val overdueList = rows.asSequence()
            .filter { it.task.isOverdue(now) }
            .mapNotNull { row -> row.task.deadline?.let { row.toDashboardRow(it) } }
            .sortedBy(DashboardTaskRow::deadline)
            .take(OVERDUE_LIST_LIMIT)
            .toList()

        return DashboardSummary(
            total = total,
            inProgress = inProgress,
            overdue = overdue,
            done = done,
            blocker = blocker,
            completionRate = completionRate,
            statusDistribution = statusDistribution,
            urgent = urgent,
            overdueList = overdueList,
        )
    }

    private fun TaskEntity.isOverdue(now: Instant): Boolean {
        val d = deadline ?: return false
        if (status == WIRE_COMPLETED) return false
        return d.isBefore(now)
    }

    private fun TaskWithAssignees.toDashboardRow(deadline: Instant): DashboardTaskRow =
        DashboardTaskRow(
            id = task.id,
            title = task.title,
            status = task.status,
            priority = task.priority,
            deadline = deadline,
            primaryAssigneeName = assignees.firstOrNull()?.fullName,
            assigneeNamesJoined = assignees.joinToString(", ") { it.fullName },
        )
}
