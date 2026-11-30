package uz.hokimiyat.core.network.auth

import dagger.Lazy
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import retrofit2.HttpException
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
 *   - on auth-failure (401/403/422 from /auth/refresh, or no refresh token):
 *     clear tokens + emit [UnauthorizedSignal]
 *   - on transient failures (network drop, 5xx, timeout): keep tokens so the
 *     next request can retry — session must survive flaky connectivity.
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
     * [UnauthorizedSignal] is emitted only on real auth failure.
     */
    suspend fun refreshOnce(staleToken: String?): String? = mutex.withLock {
        val current = tokenStore.accessToken()
        if (!current.isNullOrBlank() && current != staleToken) return@withLock current

        val refreshToken = tokenStore.refreshToken()
        if (refreshToken.isNullOrBlank()) {
            // No refresh token but we still hold a stale access — wipe inline
            // so concurrent callers exiting the mutex see cleared state, not
            // just the async [SessionController] reaction.
            tokenStore.clear()
            unauthorizedSignal.signal()
            return@withLock null
        }

        try {
            val fresh = refreshApiProvider.get().refresh(RefreshRequest(refreshToken))
            tokenStore.setTokens(fresh.accessToken, fresh.refreshToken)
            fresh.accessToken
        } catch (t: CancellationException) {
            throw t
        } catch (t: HttpException) {
            if (t.code() in AUTH_FAILURE_CODES) {
                // Server actively rejected the refresh token — session is dead,
                // wipe local state so the user is sent back to login.
                Timber.tag("RefreshCoordinator")
                    .w(t, "refresh rejected (${t.code()}) — clearing tokens")
                tokenStore.clear()
                unauthorizedSignal.signal()
            } else {
                // 5xx / unexpected status — server hiccup, not an auth problem.
                // Keep tokens so the next request can refresh again.
                Timber.tag("RefreshCoordinator")
                    .w(t, "refresh transient http error (${t.code()}) — keeping tokens")
            }
            null
        } catch (t: Throwable) {
            // Network failure (timeout, DNS, no connectivity, TLS reset). Don't
            // log out — the user is offline, not unauthenticated. Tokens stay
            // until the server explicitly rejects them.
            Timber.tag("RefreshCoordinator")
                .w(t, "refresh transient failure — keeping tokens")
            null
        }
    }

    private companion object {
        // 401/403 = invalid/expired refresh token; 422 = malformed body
        // (some FastAPI deployments return 422 for revoked tokens too).
        val AUTH_FAILURE_CODES = setOf(401, 403, 422)
    }
}
