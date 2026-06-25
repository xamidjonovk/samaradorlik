package uz.hokimiyat.core.network.auth

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.launch
import timber.log.Timber
import uz.hokimiyat.core.common.coroutine.ApplicationScope
import uz.hokimiyat.core.datastore.tokens.TokenStore

/**
 * Process-scoped collector for [UnauthorizedSignal]. Every emit means refresh
 * has hard-failed (rejected refresh token, missing refresh token, retry cap
 * exhausted) — wipe persisted auth so [TokenStore.userIdFlow] flips to null,
 * which the boot/auth UI observes and routes back to login.
 *
 * Owned by [ApplicationScope] so the collector survives Activity recreation.
 * Started once from [uz.hokimiyat.platform.HokimiyatApp.onCreate]; later calls
 * are no-ops. Companion to [WsSessionController]/[PushSessionController].
 */
@Singleton
class SessionController @Inject constructor(
    private val tokenStore: TokenStore,
    private val unauthorizedSignal: UnauthorizedSignal,
    @ApplicationScope private val appScope: CoroutineScope,
) {

    @Volatile private var observerJob: Job? = null

    fun start() {
        if (observerJob?.isActive == true) return
        observerJob = appScope.launch {
            unauthorizedSignal.events.collect {
                Timber.tag("SessionController").i("unauthorized — clearing session")
                tokenStore.clear()
            }
        }
    }

    internal fun stopForTest() {
        observerJob?.cancel()
        observerJob = null
    }
}
