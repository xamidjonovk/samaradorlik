package uz.hokimiyat.feature.kanban.domain

import com.google.common.truth.Truth.assertThat
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Test
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

class KanbanViewConfigCodecTest {

    @Test
    fun `default config round-trips`() {
        val cfg = DEFAULT_VIEW_CONFIG
        val parsed = cfg.toWireJson().toKanbanViewConfig()
        assertThat(parsed).isEqualTo(cfg)
    }

    @Test
    fun `populated config round-trips`() {
        val cfg = KanbanViewConfig(
            filters = KanbanFilters(
                priority = TaskPriority.High,
                type = TaskType.Urgent,
                assigneeId = "u-42",
                search = "report",
            ),
            visibleColumns = listOf(TaskStatus.InProgress, TaskStatus.InReview),
            sort = KanbanSort.Deadline,
        )
        val parsed = cfg.toWireJson().toKanbanViewConfig()
        assertThat(parsed).isEqualTo(cfg)
    }

    @Test
    fun `wire shape matches mobile contract`() {
        val cfg = KanbanViewConfig(
            filters = KanbanFilters(priority = TaskPriority.Medium, search = "abc"),
            visibleColumns = listOf(TaskStatus.Assigned, TaskStatus.Completed),
            sort = KanbanSort.CreatedAt,
        )
        val json = cfg.toWireJson() as JsonObject
        // priority key + null preservation for unset filters — same shape
        // mobile/src/lib/kanbanFilters.ts produces.
        assertThat(json.keys).containsExactly("filters", "visible_columns", "sort")
        val filters = json["filters"] as JsonObject
        assertThat(filters.keys)
            .containsExactly("priority", "type", "assignee_id", "search")
    }

    @Test
    fun `partial blob falls back to defaults`() {
        // Old client wrote no `sort` and no `visible_columns`.
        val raw = Json.parseToJsonElement(
            """{ "filters": { "priority": "high" } }""",
        )
        val cfg = raw.toKanbanViewConfig()
        assertThat(cfg.filters.priority).isEqualTo(TaskPriority.High)
        assertThat(cfg.sort).isEqualTo(KanbanSort.Priority)
        assertThat(cfg.visibleColumns).isEqualTo(KANBAN_COLUMNS)
    }

    @Test
    fun `empty visible_columns falls back to canonical list`() {
        val raw = Json.parseToJsonElement(
            """{ "visible_columns": [] }""",
        )
        val cfg = raw.toKanbanViewConfig()
        assertThat(cfg.visibleColumns).isEqualTo(KANBAN_COLUMNS)
    }

    @Test
    fun `unknown sort key resolves to default`() {
        val raw = Json.parseToJsonElement(
            """{ "sort": "made_up" }""",
        )
        val cfg = raw.toKanbanViewConfig()
        assertThat(cfg.sort).isEqualTo(KanbanSort.Priority)
    }
}
