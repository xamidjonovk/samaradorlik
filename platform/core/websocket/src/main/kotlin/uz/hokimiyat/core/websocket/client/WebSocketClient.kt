package uz.hokimiyat.core.websocket.client

import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.ProcessLifecycleOwner
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import timber.log.Timber
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.websocket.config.WsConfig
import uz.hokimiyat.core.websocket.event.WsEvent

/**
 * Long-lived WebSocket bridge to the Hokimiyat realtime channel.
 *
 * Lifecycle
 * - [connect] sets the *intent*. The actual socket only opens while the
 *   process is foregrounded (ProcessLifecycleOwner = STARTED) — mirrors
 *   mobile/src/lib/ws.ts AppState gating so background apps don't burn
 *   battery on a socket they can't render.
 * - [disconnect] clears intent + tears down. Called on logout.
 *
 * Reconnect
 * - Exponential backoff: 1s → 2s → 4s → 8s → ... capped at 30s. Reset on
 *   successful onOpen.
 *
 * Heartbeat
 * - Plain "ping" text frame every 30s while connected. Server replies "pong"
 *   which is filtered out before [events] emission.
 *
 * Event surface
 * - [events] — every decoded WsEvent. SharedFlow with a small replay buffer
 *   so a feature collecting late doesn't miss the burst from a tab switch.
 * - [topic] — convenience filter; equivalent to `events.filter { it.type == name }`.
 */
@Singleton
class WebSocketClient @Inject constructor(
    private val okHttpClient: OkHttpClient,
    private val config: WsConfig,
    private val tokenStore: TokenStore,
    private val json: Json,
) : DefaultLifecycleObserver {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val mutex = Mutex()

    private val _events = MutableSharedFlow<WsEvent>(
        replay = 0,
        extraBufferCapacity = 64,
        onBufferOverflow = BufferOverflow.DROP_OLDEST,
    )
    val events: SharedFlow<WsEvent> = _events.asSharedFlow()

    private val _connectionState = MutableStateFlow(ConnectionState.Disconnected)
    val connectionState: StateFlow<ConnectionState> = _connectionState.asStateFlow()

    private var userId: String? = null
    private var explicitlyClosed = true
    private var foregrounded = false

    // projects-2jnn.5: per-task channel intents. Persisted across reconnects so
    // the comment thread on a still-open detail screen rebinds without help
    // from the caller. Cleared on disconnect (logout).
    private val taskSubs: MutableSet<String> = mutableSetOf()

    @Volatile private var socket: WebSocket? = null
    private var heartbeatJob: Job? = null
    private var reconnectJob: Job? = null
    private var reconnectDelayMs = INITIAL_RECONNECT_DELAY_MS

    init {
        // bind once for the process lifetime; observer is idempotent.
        ProcessLifecycleOwner.get().lifecycle.addObserver(this)
    }

    /**
     * Mark intent to keep a socket open for [userId]. The socket itself only
     * opens once the process reaches STARTED; subsequent foreground/background
     * transitions are handled automatically.
     */
    fun connect(userId: String) {
        scope.launch {
            mutex.withLock {
                this@WebSocketClient.userId = userId
                explicitlyClosed = false
                if (foregrounded && socket == null) openLocked()
            }
        }
    }

    /** Clear intent and tear down the socket. Called on logout. */
    fun disconnect() {
        scope.launch {
            mutex.withLock {
                explicitlyClosed = true
                userId = null
                taskSubs.clear()
                cancelReconnectLocked()
                closeSocketLocked()
            }
        }
    }

    fun topic(name: String): Flow<WsEvent> = events.filter { it.type == name }

    // ── Per-task channel (projects-2jnn.5) ─────────────────────────────────

    /**
     * Mark intent to receive `comment.created`/`updated`/`deleted` events for
     * [taskId]. The actual `subscribe_task` frame is sent if a socket is open;
     * otherwise the intent is replayed on the next [Listener.onOpen]. Idempotent.
     */
    fun subscribeTask(taskId: String) {
        if (!taskId.isWireSafe()) return
        scope.launch {
            mutex.withLock {
                if (!taskSubs.add(taskId)) return@withLock
                socket?.let { sendActionLocked(it, "subscribe_task", taskId) }
            }
        }
    }

    /**
     * Drop the subscription intent for [taskId] and tell the server. Safe to
     * call when the socket is down — the intent is just removed from the
     * replay set so a future reconnect won't re-bind it.
     */
    fun unsubscribeTask(taskId: String) {
        if (!taskId.isWireSafe()) return
        scope.launch {
            mutex.withLock {
                if (!taskSubs.remove(taskId)) return@withLock
                socket?.let { sendActionLocked(it, "unsubscribe_task", taskId) }
            }
        }
    }

    private fun sendActionLocked(ws: WebSocket, action: String, taskId: String) {
        // Hand-roll the JSON: payload is two opaque strings (action +
        // server-generated UUID) so a templated string is safer than pulling
        // kotlinx.serialization for a 60-byte frame on the hot path. Inputs
        // are pre-validated by [isWireSafe] so the literal can't escape.
        ws.send("{\"action\":\"$action\",\"task_id\":\"$taskId\"}")
    }

    /**
     * Conservative whitelist for inputs that go straight into a literal JSON
     * string without escaping. UUIDs satisfy this trivially; any other shape
     * the server might accept later should switch to a real encoder.
     */
    private fun String.isWireSafe(): Boolean =
        isNotBlank() && all { it.isLetterOrDigit() || it == '-' || it == '_' }

    // ── Lifecycle ──────────────────────────────────────────────────────────

    override fun onStart(owner: LifecycleOwner) {
        scope.launch {
            mutex.withLock {
                foregrounded = true
                if (!explicitlyClosed && userId != null && socket == null) {
                    openLocked()
                }
            }
        }
    }

    override fun onStop(owner: LifecycleOwner) {
        scope.launch {
            mutex.withLock {
                foregrounded = false
                cancelReconnectLocked()
                closeSocketLocked()
            }
        }
    }

    // ── Internals (called under mutex) ─────────────────────────────────────

    private suspend fun openLocked() {
        val uid = userId ?: return
        val token = tokenStore.accessToken()
        if (token.isNullOrBlank()) {
            // No token yet — wait for caller to retry once login completes.
            return
        }

        _connectionState.value = ConnectionState.Connecting

        val url = "${config.baseUrl.trimEnd('/')}/$uid?token=$token"
        val request = Request.Builder().url(url).build()
        socket = okHttpClient.newWebSocket(request, Listener())
    }

    private fun closeSocketLocked() {
        heartbeatJob?.cancel(); heartbeatJob = null
        socket?.cancel()
        socket = null
        _connectionState.value = ConnectionState.Disconnected
    }

    private fun cancelReconnectLocked() {
        reconnectJob?.cancel(); reconnectJob = null
        reconnectDelayMs = INITIAL_RECONNECT_DELAY_MS
    }

    private fun scheduleReconnect() {
        if (reconnectJob?.isActive == true) return
        reconnectJob = scope.launch {
            delay(reconnectDelayMs)
            reconnectDelayMs = nextBackoffMs(reconnectDelayMs)
            mutex.withLock {
                if (!explicitlyClosed && foregrounded && userId != null && socket == null) {
                    openLocked()
                }
            }
        }
    }

    private fun startHeartbeat() {
        heartbeatJob?.cancel()
        heartbeatJob = scope.launch {
            while (isActive) {
                delay(HEARTBEAT_INTERVAL_MS)
                socket?.send("ping")
            }
        }
    }

    // ── OkHttp listener ────────────────────────────────────────────────────

    private inner class Listener : WebSocketListener() {

        override fun onOpen(webSocket: WebSocket, response: Response) {
            _connectionState.value = ConnectionState.Connected
            reconnectDelayMs = INITIAL_RECONNECT_DELAY_MS
            startHeartbeat()
            // projects-2jnn.5: replay every still-active per-task subscription
            // so a reconnect (backgrounded app, network hiccup) restores the
            // detail screen's comment fan-out without UI involvement.
            scope.launch {
                mutex.withLock {
                    val ws = socket ?: return@withLock
                    for (id in taskSubs) sendActionLocked(ws, "subscribe_task", id)
                }
            }
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            if (text == "pong") return
            val event = runCatching { json.decodeFromString(WsEvent.serializer(), text) }
                .onFailure { Timber.tag(TAG).w(it, "ws decode failed: %s", text) }
                .getOrNull()
                ?: return
            _events.tryEmit(event)
        }

        override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
            // Server only emits text frames. Ignore binary so we don't
            // accidentally interpret a stray frame as JSON.
        }

        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            webSocket.close(code, null)
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            handleDrop()
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            Timber.tag(TAG).w(t, "ws failure (code=%s)", response?.code)
            handleDrop()
        }

        private fun handleDrop() {
            heartbeatJob?.cancel(); heartbeatJob = null
            socket = null
            _connectionState.value = ConnectionState.Disconnected
            if (!explicitlyClosed && foregrounded && userId != null) {
                scheduleReconnect()
            }
        }
    }

    /** Used by tests — release the internal scope. Not intended for app code. */
    internal fun shutdownForTest() {
        scope.cancel()
    }

    internal companion object {
        const val TAG = "WS"
        const val INITIAL_RECONNECT_DELAY_MS = 1_000L
        const val MAX_RECONNECT_DELAY_MS = 30_000L
        const val RECONNECT_MULTIPLIER = 2.0
        const val HEARTBEAT_INTERVAL_MS = 30_000L

        internal fun nextBackoffMs(currentMs: Long): Long =
            (currentMs * RECONNECT_MULTIPLIER)
                .toLong()
                .coerceAtMost(MAX_RECONNECT_DELAY_MS)
    }
}
