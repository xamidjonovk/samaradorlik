package uz.hokimiyat.core.websocket.event

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

/**
 * Mirrors `WsEvent` in shared/src/types/index.ts:
 *   { "event": "task.assigned", "data": { ... } }
 *
 * `data` is kept as a raw JsonObject — feature modules know their own event
 * payload shapes and decode on demand. Keeping it untyped here avoids forcing
 * core:websocket to depend on every feature's domain types.
 */
@Serializable
data class WsEvent(
    @SerialName("event") val type: String,
    @SerialName("data") val data: JsonObject = JsonObject(emptyMap()),
)
