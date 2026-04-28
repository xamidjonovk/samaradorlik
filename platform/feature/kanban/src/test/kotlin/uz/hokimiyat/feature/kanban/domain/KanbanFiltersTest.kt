package uz.hokimiyat.feature.kanban.domain

import com.google.common.truth.Truth.assertThat
import java.time.Instant
import org.junit.Test
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

class KanbanFiltersTest {

    @Test
    fun `KANBAN_COLUMNS matches mobile order`() {
        assertThat(KANBAN_COLUMNS).containsExactly(
            TaskStatus.Assigned,
            TaskStatus.InProgress,
            TaskStatus.Blocker,
            TaskStatus.Review,
            TaskStatus.Done,
        ).inOrder()
    }

    @Test
    fun `DEFAULT_VIEW_CONFIG mirrors mobile defaults`() {
        val c = DEFAULT_VIEW_CONFIG
        assertThat(c.filters.priority).isNull()
        assertThat(c.filters.type).isNull()
        assertThat(c.filters.assigneeId).isNull()
        assertThat(c.filters.search).isEmpty()
        assertThat(c.visibleColumns).isEqualTo(KANBAN_COLUMNS)
        assertThat(c.sort).isEqualTo(KanbanSort.Priority)
    }

    @Test
    fun `KanbanSort wire round-trips`() {
        for (s in KanbanSort.entries) {
            assertThat(KanbanSort.fromWire(s.wire)).isEqualTo(s)
        }
        assertThat(KanbanSort.fromWire("nope")).isNull()
    }

    @Test
    fun `KanbanFilters isActive ignores assigneeId per mobile semantics`() {
        // `filtersActive` on web only counts priority, type, search — assignee
        // filter has its own UI state (the "Mine" toggle) that isn't part of
        // the chip-row pulse.
        assertThat(KanbanFilters().isActive()).isFalse()
        assertThat(KanbanFilters(assigneeId = "u1").isActive()).isFalse()
        assertThat(KanbanFilters(priority = TaskPriority.High).isActive()).isTrue()
        assertThat(KanbanFilters(type = TaskType.Urgent).isActive()).isTrue()
        assertThat(KanbanFilters(search = "x").isActive()).isTrue()
    }

    @Test
    fun `normalizeViewConfig recovers default columns when empty`() {
        val raw = KanbanViewConfig(visibleColumns = emptyList())
        assertThat(normalizeViewConfig(raw).visibleColumns).isEqualTo(KANBAN_COLUMNS)
    }

    @Test
    fun `normalizeViewConfig preserves explicit visibleColumns`() {
        val explicit = listOf(TaskStatus.Assigned, TaskStatus.Done)
        val raw = KanbanViewConfig(visibleColumns = explicit)
        assertThat(normalizeViewConfig(raw).visibleColumns).isEqualTo(explicit)
    }

    @Test
    fun `viewConfigEqual ignores differences that normalize away`() {
        val a = KanbanViewConfig(visibleColumns = emptyList())
        val b = KanbanViewConfig(visibleColumns = KANBAN_COLUMNS)
        assertThat(viewConfigEqual(a, b)).isTrue()
    }

    @Test
    fun `viewConfigEqual rejects different sorts`() {
        val a = KanbanViewConfig(sort = KanbanSort.Priority)
        val b = KanbanViewConfig(sort = KanbanSort.Deadline)
        assertThat(viewConfigEqual(a, b)).isFalse()
    }

    // ---- applyFilters ----

    @Test
    fun `applyFilters by priority drops mismatches`() {
        val tasks = listOf(
            card("a", priority = TaskPriority.High),
            card("b", priority = TaskPriority.Medium),
        )
        val out = applyFilters(
            tasks,
            KanbanViewConfig(filters = KanbanFilters(priority = TaskPriority.High)),
        )
        assertThat(out.map(KanbanCard::id)).containsExactly("a")
    }

    @Test
    fun `applyFilters by type drops mismatches`() {
        val tasks = listOf(
            card("a", type = TaskType.Simple),
            card("b", type = TaskType.Urgent),
        )
        val out = applyFilters(
            tasks,
            KanbanViewConfig(filters = KanbanFilters(type = TaskType.Urgent)),
        )
        assertThat(out.map(KanbanCard::id)).containsExactly("b")
    }

    @Test
    fun `applyFilters by assigneeId matches any assignee on the task`() {
        val tasks = listOf(
            card("a", assigneeIds = listOf("u1", "u2")),
            card("b", assigneeIds = listOf("u3")),
        )
        val out = applyFilters(
            tasks,
            KanbanViewConfig(filters = KanbanFilters(assigneeId = "u2")),
        )
        assertThat(out.map(KanbanCard::id)).containsExactly("a")
    }

    @Test
    fun `applyFilters search is case-insensitive over title and description`() {
        val tasks = listOf(
            card("a", title = "Quarterly Review"),
            card("b", title = "Misc", description = "look up REview agenda"),
            card("c", title = "Onboarding", description = "no match"),
        )
        val out = applyFilters(
            tasks,
            KanbanViewConfig(filters = KanbanFilters(search = "review")),
        )
        assertThat(out.map(KanbanCard::id)).containsExactly("a", "b").inOrder()
    }

    @Test
    fun `applyFilters whitespace search is treated as no filter`() {
        val tasks = listOf(card("a"), card("b"))
        val out = applyFilters(
            tasks,
            KanbanViewConfig(filters = KanbanFilters(search = "   ")),
        )
        assertThat(out).hasSize(2)
    }

    @Test
    fun `applyFilters combines all predicates with AND`() {
        val tasks = listOf(
            card(
                "a",
                priority = TaskPriority.High,
                type = TaskType.Urgent,
                assigneeIds = listOf("u1"),
                title = "Audit",
            ),
            card(
                "b",
                priority = TaskPriority.High,
                type = TaskType.Simple,
                assigneeIds = listOf("u1"),
                title = "Audit",
            ),
            card(
                "c",
                priority = TaskPriority.High,
                type = TaskType.Urgent,
                assigneeIds = listOf("u2"),
                title = "Audit",
            ),
        )
        val out = applyFilters(
            tasks,
            KanbanViewConfig(
                filters = KanbanFilters(
                    priority = TaskPriority.High,
                    type = TaskType.Urgent,
                    assigneeId = "u1",
                    search = "audit",
                ),
            ),
        )
        assertThat(out.map(KanbanCard::id)).containsExactly("a")
    }

    // ---- sortTasks ----

    @Test
    fun `sortTasks priority orders high before medium before low`() {
        val tasks = listOf(
            card("low", priority = TaskPriority.Low),
            card("hi", priority = TaskPriority.High),
            card("mid", priority = TaskPriority.Medium),
        )
        val out = sortTasks(tasks, KanbanSort.Priority)
        assertThat(out.map(KanbanCard::id)).containsExactly("hi", "mid", "low").inOrder()
    }

    @Test
    fun `sortTasks priority breaks ties on earlier deadline`() {
        val tasks = listOf(
            card("late", priority = TaskPriority.High, deadline = at("2026-05-10T00:00:00Z")),
            card("early", priority = TaskPriority.High, deadline = at("2026-05-01T00:00:00Z")),
        )
        val out = sortTasks(tasks, KanbanSort.Priority)
        assertThat(out.map(KanbanCard::id)).containsExactly("early", "late").inOrder()
    }

    @Test
    fun `sortTasks priority leaves no-deadline ties alone`() {
        // Web returns 0 for tied priority + missing deadlines, which means
        // sortedWith preserves insertion order for that group.
        val tasks = listOf(
            card("a", priority = TaskPriority.High, deadline = null),
            card("b", priority = TaskPriority.High, deadline = null),
        )
        val out = sortTasks(tasks, KanbanSort.Priority)
        assertThat(out.map(KanbanCard::id)).containsExactly("a", "b").inOrder()
    }

    @Test
    fun `sortTasks deadline puts dated tasks ahead of undated ones`() {
        val tasks = listOf(
            card("none", deadline = null),
            card("late", deadline = at("2026-06-01T00:00:00Z")),
            card("early", deadline = at("2026-05-01T00:00:00Z")),
        )
        val out = sortTasks(tasks, KanbanSort.Deadline)
        assertThat(out.map(KanbanCard::id))
            .containsExactly("early", "late", "none")
            .inOrder()
    }

    @Test
    fun `sortTasks createdAt is most recent first`() {
        val tasks = listOf(
            card("old", createdAt = at("2026-04-01T00:00:00Z")),
            card("new", createdAt = at("2026-04-20T00:00:00Z")),
            card("mid", createdAt = at("2026-04-10T00:00:00Z")),
        )
        val out = sortTasks(tasks, KanbanSort.CreatedAt)
        assertThat(out.map(KanbanCard::id)).containsExactly("new", "mid", "old").inOrder()
    }

    @Test
    fun `sortTasks does not mutate input`() {
        val tasks = listOf(
            card("low", priority = TaskPriority.Low),
            card("hi", priority = TaskPriority.High),
        )
        val original = tasks.toList()
        sortTasks(tasks, KanbanSort.Priority)
        assertThat(tasks).isEqualTo(original)
    }

    // ---- helpers ----

    private fun card(
        id: String,
        title: String = "Task $id",
        description: String? = null,
        status: TaskStatus = TaskStatus.Assigned,
        priority: TaskPriority = TaskPriority.Medium,
        type: TaskType = TaskType.Simple,
        deadline: Instant? = null,
        createdAt: Instant = at("2026-04-01T00:00:00Z"),
        assigneeIds: List<String> = emptyList(),
    ) = KanbanCard(
        id = id,
        title = title,
        description = description,
        status = status,
        priority = priority,
        type = type,
        deadline = deadline,
        createdAt = createdAt,
        assigneeIds = assigneeIds,
    )

    private fun at(iso: String): Instant = Instant.parse(iso)
}
