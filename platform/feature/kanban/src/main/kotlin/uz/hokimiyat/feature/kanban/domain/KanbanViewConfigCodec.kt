package uz.hokimiyat.feature.kanban.domain

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

/**
 * Wire codec for [KanbanViewConfig]. The backend stores `config` as a
 * free-form JSONB (`SavedView.config` in `backend/app/domains/saved_views/
 * models.py`); the schema is a client-side contract documented in
 * `shared/src/types/index.ts`. Round-trip target is the TS shape produced
 * by `mobile/src/lib/kanbanFilters.ts:normalizeViewConfig` so the same row
 * round-trips between the React Native client and the Android client
 * without translation.
 */
fun KanbanViewConfig.toWireJson(): JsonElement = buildJsonObject {
    put("filters", buildJsonObject {
        put("priority", filters.priority?.wire?.let { JsonPrimitive(it) } ?: JsonNull)
        put("type", filters.type?.wire?.let { JsonPrimitive(it) } ?: JsonNull)
        put("assignee_id", filters.assigneeId?.let { JsonPrimitive(it) } ?: JsonNull)
        put("search", JsonPrimitive(filters.search))
    })
    put("visible_columns", buildJsonArray {
        visibleColumns.forEach { add(JsonPrimitive(it.wire)) }
    })
    put("sort", JsonPrimitive(sort.wire))
}

/**
 * Parse a server-stored `config` blob into [KanbanViewConfig]. Unknown or
 * missing fields fall back to the defaults from [DEFAULT_VIEW_CONFIG] so a
 * partial payload (e.g. an older client wrote no `sort`) still produces a
 * usable view rather than throwing. Mirrors the defensive parsing in TS's
 * [normalizeViewConfig].
 */
fun JsonElement.toKanbanViewConfig(): KanbanViewConfig {
    val obj = this as? JsonObject ?: return DEFAULT_VIEW_CONFIG

    val filtersObj = obj["filters"] as? JsonObject
    val filters = if (filtersObj == null) {
        KanbanFilters()
    } else {
        KanbanFilters(
            priority = filtersObj["priority"]?.stringOrNull()?.let(TaskPriority::fromWire),
            type = filtersObj["type"]?.stringOrNull()?.let(TaskType::fromWire),
            assigneeId = filtersObj["assignee_id"]?.stringOrNull(),
            search = filtersObj["search"]?.stringOrNull().orEmpty(),
        )
    }

    val visibleColumns = (obj["visible_columns"] as? JsonArray)
        ?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.let(TaskStatus::fromWire) }
        ?.takeIf { it.isNotEmpty() }
        ?: KANBAN_COLUMNS

    val sort = obj["sort"]?.stringOrNull()?.let(KanbanSort::fromWire) ?: KanbanSort.Priority

    return KanbanViewConfig(filters = filters, visibleColumns = visibleColumns, sort = sort)
}

private fun JsonElement.stringOrNull(): String? =
    (this as? JsonPrimitive)?.takeIf { it.isString || it !is JsonNull }?.contentOrNull
