package uz.hokimiyat.core.data.realtime

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.flow.map
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import uz.hokimiyat.core.websocket.client.WebSocketClient

/**
 * projects-2jnn.5 — feature-facing facade over the per-task WS channel.
 *
 * Encapsulates the [WebSocketClient] dependency so feature modules don't pull
 * `core:websocket` into their build graph. Feature opens a comment thread via
 * [subscribe], collects [commentCreated] for live fan-out, and calls
 * [unsubscribe] when the screen tears down. Replay-on-reconnect is handled
 * inside [WebSocketClient].
 */
@Singleton
class TaskCommentRealtime @Inject constructor(
    private val webSocketClient: WebSocketClient,
) {

    fun subscribe(taskId: String) {
        webSocketClient.subscribeTask(taskId)
    }

    fun unsubscribe(taskId: String) {
        webSocketClient.unsubscribeTask(taskId)
    }

    /**
     * Emits exactly the `task.comment_created` events whose payload `task_id`
     * matches [taskId]. Backend guarantees recipients are scoped to the
     * subscriber set, but the filter is a cheap belt-and-suspenders so a
     * stray fan-out (e.g. multi-task subscriber sharing one socket) doesn't
     * trigger spurious refetches on unrelated screens.
     */
    fun commentCreated(taskId: String): Flow<TaskCommentEvent> =
        webSocketClient.topic(EVENT_COMMENT_CREATED)
            .filter { it.data.taskId() == taskId }
            .map {
                TaskCommentEvent(
                    taskId = taskId,
                    commentId = it.data.stringField("comment_id"),
                    authorId = it.data.stringField("author_id"),
                )
            }

    private fun JsonObject.taskId(): String? = stringField("task_id")

    private fun JsonObject.stringField(key: String): String? =
        this[key]?.jsonPrimitive?.contentOrNull?.takeIf { it.isNotBlank() }

    private companion object {
        const val EVENT_COMMENT_CREATED = "task.comment_created"
    }
}

/**
 * projects-2jnn.5 — domain projection of the `task.comment_created` payload.
 * Identifiers only — feature code refetches the thread page rather than
 * trusting the event to carry full content (server is the source of truth
 * for ordering, formatting, and any future server-side transforms).
 */
data class TaskCommentEvent(
    val taskId: String,
    val commentId: String?,
    val authorId: String?,
)
