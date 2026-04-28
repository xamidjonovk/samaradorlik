package uz.hokimiyat.core.websocket.client

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.coroutine.ApplicationScope
import uz.hokimiyat.core.datastore.tokens.TokenStore

/**
 * Drives [WebSocketClient] lifecycle from the persisted auth state.
 *
 * - On a non-null `userId` from [TokenStore.userIdFlow]: declare connect intent.
 *   The client itself only opens a real socket while the process is foregrounded
 *   (see [WebSocketClient]).
 * - On a `userId` transition to non-null *or* to a different non-null id: re-issue
 *   connect so a relogin under a different account rebinds the topic.
 * - On `userId == null` (logout / token clear): tear down.
 *
 * Owned by an injected [ApplicationScope] so the observer survives any single
 * Activity/ViewModel and only ends when the process dies. Started once from
 * [uz.hokimiyat.platform.HokimiyatApp.onCreate]; calls after the first are no-ops.
 */
@Singleton
class WsSessionController @Inject constructor(
    private val tokenStore: TokenStore,
    private val webSocketClient: WebSocketClient,
    @ApplicationScope private val appScope: CoroutineScope,
) {

    @Volatile private var observerJob: Job? = null

    fun start() {
        if (observerJob?.isActive == true) return
        observerJob = appScope.launch {
            tokenStore.userIdFlow
                .distinctUntilChanged()
                .collect { userId ->
                    if (userId.isNullOrBlank()) {
                        webSocketClient.disconnect()
                    } else {
                        webSocketClient.connect(userId)
                    }
                }
        }
    }

    /** Test-only — stop observing without tearing down [appScope]. */
    internal fun stopForTest() {
        observerJob?.cancel()
        observerJob = null
    }
}
