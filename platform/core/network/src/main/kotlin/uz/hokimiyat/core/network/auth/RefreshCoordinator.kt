package uz.hokimiyat.core.network.auth

import dagger.Lazy
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import timber.log.Timber
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.RefreshApi
import uz.hokimiyat.core.network.api.RefreshRequest

/**
 * Single-flight refresh entry point shared by [TokenAuthenticator] (401-driven)
 * and [RefreshTokenUseCase] in feature:auth (user-driven). Mirrors the response
 * interceptor in shared/src/api/index.ts:
 *   - one refresh in flight at a time
 *   - if a parallel caller already refreshed, return the fresh token instead
 *     of hitting the network again
 *   - on failure: clear tokens + emit [UnauthorizedSignal]
 *
 * [RefreshApi] is wrapped in [Lazy] because it's served by the Retrofit
 * instance whose OkHttpClient holds [TokenAuthenticator] — eager injection
 * would deadlock at graph creation.
 */
@Singleton
class RefreshCoordinator @Inject constructor(
    private val tokenStore: TokenStore,
    private val refreshApiProvider: Lazy<RefreshApi>,
    private val unauthorizedSignal: UnauthorizedSignal,
) {

    private val mutex = Mutex()

    /**
     * Refresh once. If a concurrent caller already swapped tokens (current
     * differs from [staleToken]), short-circuit with the fresh token.
     * Returns null on failure — caller decides how to surface the error;
     * [UnauthorizedSignal] is emitted from here exactly once per failure.
     */
    suspend fun refreshOnce(staleToken: String?): String? = mutex.withLock {
        val current = tokenStore.accessToken()
        if (!current.isNullOrBlank() && current != staleToken) return@withLock current

        val refreshToken = tokenStore.refreshToken()
        if (refreshToken.isNullOrBlank()) {
            unauthorizedSignal.signal()
            return@withLock null
        }

        try {
            val fresh = refreshApiProvider.get().refresh(RefreshRequest(refreshToken))
            tokenStore.setTokens(fresh.accessToken, fresh.refreshToken)
            fresh.accessToken
        } catch (t: Throwable) {
            Timber.tag("RefreshCoordinator").w(t, "refresh failed — clearing tokens")
            tokenStore.clear()
            unauthorizedSignal.signal()
            null
        }
    }
}
