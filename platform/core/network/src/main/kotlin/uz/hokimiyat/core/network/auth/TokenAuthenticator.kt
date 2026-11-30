package uz.hokimiyat.core.network.auth

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.runBlocking
import okhttp3.Authenticator
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route

/**
 * 401 → refresh + retry. The single-flight gate, mutex, and token rotation
 * live in [RefreshCoordinator]; this class only handles the OkHttp
 * `Authenticator` contract (skip auth endpoints, cap retries, decorate the
 * retried request with the new bearer).
 */
@Singleton
class TokenAuthenticator @Inject constructor(
    private val refreshCoordinator: RefreshCoordinator,
    private val unauthorizedSignal: UnauthorizedSignal,
) : Authenticator {

    override fun authenticate(route: Route?, response: Response): Request? {
        val originalRequest = response.request

        if (originalRequest.url.encodedPath.isAuthEndpoint()) {
            // The refresh call itself failed — escalate without retrying.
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

        val freshToken = runBlocking { refreshCoordinator.refreshOnce(staleToken) }
            ?: return null

        return originalRequest.newBuilder()
            .removeHeader("Authorization")
            .addHeader("Authorization", "Bearer $freshToken")
            .build()
    }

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
