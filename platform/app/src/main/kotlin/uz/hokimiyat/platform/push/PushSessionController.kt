package uz.hokimiyat.platform.push

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch
import timber.log.Timber
import uz.hokimiyat.core.common.coroutine.ApplicationScope
import uz.hokimiyat.core.datastore.tokens.TokenStore

/**
 * Process-wide observer that keeps the backend's FCM device-token row in sync
 * with the active session. Pairs with [uz.hokimiyat.core.websocket.client.WsSessionController]:
 *
 *  - userId becomes non-null  ⇒ register/heartbeat the current FCM token
 *  - userId becomes null      ⇒ best-effort server unregister + local wipe
 *
 * Solves the post-update bug where a freshly-issued FCM token never reaches
 * the server because the previous flow only registered during interactive
 * login. After [start] the controller fires once on cold-start (cached
 * session) and on every subsequent login/logout transition.
 */
@Singleton
class PushSessionController @Inject constructor(
    private val tokenStore: TokenStore,
    private val registrar: PushRegistrar,
    @ApplicationScope private val appScope: CoroutineScope,
) {

    @Volatile private var observerJob: Job? = null

    fun start() {
        if (observerJob?.isActive == true) return
        observerJob = appScope.launch {
            tokenStore.userIdFlow
                .distinctUntilChanged()
                .collect { userId ->
                    runCatching {
                        if (userId.isNullOrBlank()) {
                            registrar.unregister()
                        } else {
                            registrar.ensureRegistered()
                        }
                    }.onFailure { Timber.tag(TAG).w(it, "session sync failed") }
                }
        }
    }

    private companion object {
        const val TAG = "PushSession"
    }
}
