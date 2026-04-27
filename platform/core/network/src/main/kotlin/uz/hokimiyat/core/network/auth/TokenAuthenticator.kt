package uz.hokimiyat.core.network.auth

import dagger.Lazy
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import okhttp3.Authenticator
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route
import timber.log.Timber
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.RefreshApi
import uz.hokimiyat.core.network.api.RefreshRequest

/**
 * Refreshes the access token on a 401, single-flight gated by [refreshMutex].
 * Mirrors the behaviour of shared/src/api/index.ts response interceptor:
 *   - skip auth endpoints
 *   - one refresh in flight at a time
 *   - on refresh failure: clear tokens + emit [UnauthorizedSignal]
 *
 * RefreshApi is wrapped in [Lazy] because it depends on the same Retrofit
 * instance this authenticator is installed on — Hilt would deadlock at
 * graph creation otherwise.
 */
@Singleton
class TokenAuthenticator @Inject constructor(
    private val tokenStore: TokenStore,
    private val refreshApiProvider: Lazy<RefreshApi>,
    private val unauthorizedSignal: UnauthorizedSignal,
) : Authenticator {

    private val refreshMutex = Mutex()

    override fun authenticate(route: Route?, response: Response): Request? {
        val originalRequest = response.request
        val originalPath = originalRequest.url.encodedPath

        if (originalPath.isAuthEndpoint()) {
            // Don't try to refresh when refresh itself failed — escalate.
            return null
        }

        if (responseCount(response) >= 2) {
            // Already retried once; give up so we don't loop on a server-side
            // hard 401 that survived a fresh token.
            unauthorizedSignal.signal()
            return null
        }

        val staleToken = originalRequest.header("Authorization")
            ?.removePrefix("Bearer ")
            ?.trim()

        return runBlocking {
            refreshMutex.withLock {
                // If a parallel call already refreshed, just retry with whatever
                // is in the store now.
                val current = tokenStore.accessToken()
                if (!current.isNullOrBlank() && current != staleToken) {
                    return@withLock originalRequest.withBearer(current)
                }

                val refreshToken = tokenStore.refreshToken()
                if (refreshToken.isNullOrBlank()) {
                    unauthorizedSignal.signal()
                    return@withLock null
                }

                runCatching { refreshApiProvider.get().refresh(RefreshRequest(refreshToken)) }
                    .onFailure { t ->
                        Timber.tag("TokenAuth").w(t, "refresh failed — clearing tokens")
                        tokenStore.clear()
                        unauthorizedSignal.signal()
                    }
                    .getOrNull()
                    ?.let { fresh ->
                        tokenStore.setTokens(fresh.accessToken, fresh.refreshToken)
                        originalRequest.withBearer(fresh.accessToken)
                    }
            }
        }
    }

    private fun Request.withBearer(token: String): Request =
        newBuilder()
            .removeHeader("Authorization")
            .addHeader("Authorization", "Bearer $token")
            .build()

    private fun responseCount(response: Response): Int {
        var count = 1
        var prior = response.priorResponse
        while (prior != null) {
            count++
            prior = prior.priorResponse
        }
        return count
    }
}
