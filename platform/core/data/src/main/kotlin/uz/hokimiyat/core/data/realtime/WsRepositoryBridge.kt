package uz.hokimiyat.core.data.realtime

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import timber.log.Timber
import uz.hokimiyat.core.common.coroutine.ApplicationScope
import uz.hokimiyat.core.data.repository.NotificationRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.websocket.client.WebSocketClient
import uz.hokimiyat.core.websocket.event.WsEvent

/**
 * P10.2 — fans the [WebSocketClient] event stream out to repository refreshes.
 *
 * Each topic is a separate collector under [ApplicationScope] so a hung handler
 * on one topic can't stall another. The mapping mirrors
 * `mobile/src/providers/Providers.tsx` WsBridge:
 *
 *   task.created         → TaskRepository.refresh()
 *   task.updated         → refreshOne(task_id) + refresh()
 *   task.status_changed  → refreshOne(task_id) + refresh()
 *   blocker.created      → refreshOne(task_id) + refresh()
 *   blocker.resolved     → refreshOne(task_id) + refresh()
 *   notification.created → NotificationRepository.loadPage(1)
 *
 * Refresh failures are logged and swallowed — the cached Flow keeps streaming
 * the prior snapshot, and the next push (or a screen-level pull-to-refresh)
 * can retry. Crashing the collector would silently break live updates for the
 * rest of the session, which is much worse than a stale row.
 */
@Singleton
class WsRepositoryBridge @Inject constructor(
    private val webSocketClient: WebSocketClient,
    private val taskRepository: TaskRepository,
    private val notificationRepository: NotificationRepository,
    private val tokenStore: TokenStore,
    @ApplicationScope private val appScope: CoroutineScope,
) {

    @Volatile private var collectorScope: CoroutineScope? = null

    fun start() {
        if (collectorScope != null) return
        val job = Job(parent = appScope.coroutineContext[Job])
        val scope = CoroutineScope(appScope.coroutineContext + job)
        collectorScope = scope

        observe(scope, TOPIC_TASK_CREATED) {
            taskRepository.refresh()
        }
        observe(scope, TOPIC_TASK_UPDATED) { event ->
            event.data.taskId()?.let { taskRepository.refreshOne(it) }
            taskRepository.refresh()
        }
        observe(scope, TOPIC_TASK_STATUS_CHANGED) { event ->
            event.data.taskId()?.let { taskRepository.refreshOne(it) }
            taskRepository.refresh()
        }
        observe(scope, TOPIC_BLOCKER_CREATED) { event ->
            event.data.taskId()?.let { taskRepository.refreshOne(it) }
            taskRepository.refresh()
        }
        observe(scope, TOPIC_BLOCKER_RESOLVED) { event ->
            event.data.taskId()?.let { taskRepository.refreshOne(it) }
            taskRepository.refresh()
        }
        observe(scope, TOPIC_NOTIFICATION_CREATED) {
            // Gate on a logged-in user so a stray push between logout and
            // socket teardown doesn't trigger an unauthenticated GET.
            if (tokenStore.userId().isNullOrBlank()) return@observe
            notificationRepository.loadPage(page = 1)
        }
    }

    /** Test/teardown helper. The app process never calls this; tests do. */
    internal fun stopForTest() {
        collectorScope?.coroutineContext?.get(Job)?.cancel()
        collectorScope = null
    }

    private fun observe(
        scope: CoroutineScope,
        topic: String,
        handler: suspend (WsEvent) -> Unit,
    ) {
        topicFlow(topic)
            .onEach { event ->
                runCatching { handler(event) }
                    .onFailure { Timber.tag(TAG).w(it, "ws %s handler failed", topic) }
            }
            .launchIn(scope)
    }

    /** Exposed for tests to substitute a fake event source. */
    internal fun topicFlow(topic: String): Flow<WsEvent> = webSocketClient.topic(topic)

    private fun JsonObject.taskId(): String? =
        this["task_id"]?.jsonPrimitive?.contentOrNull?.takeIf { it.isNotBlank() }

    private companion object {
        const val TAG = "WsBridge"

        const val TOPIC_TASK_CREATED = "task.created"
        const val TOPIC_TASK_UPDATED = "task.updated"
        const val TOPIC_TASK_STATUS_CHANGED = "task.status_changed"
        const val TOPIC_BLOCKER_CREATED = "blocker.created"
        const val TOPIC_BLOCKER_RESOLVED = "blocker.resolved"
        const val TOPIC_NOTIFICATION_CREATED = "notification.created"
    }
}
