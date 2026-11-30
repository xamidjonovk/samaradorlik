package uz.hokimiyat.core.network.auth

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.runBlocking
import okhttp3.Interceptor
import okhttp3.Response
import uz.hokimiyat.core.datastore.tokens.TokenStore

/**
 * Attaches `Authorization: Bearer <access_token>` to every request except
 * auth endpoints (login / refresh / 2fa). 401 responses are handled by
 * [TokenAuthenticator] — this interceptor doesn't retry.
 *
 * Skips injection if the caller already set Authorization (e.g. 2fa setup
 * passes a bootstrap token explicitly).
 */
@Singleton
class AuthInterceptor @Inject constructor(
    private val tokenStore: TokenStore,
) : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        val path = request.url.encodedPath

        if (request.header("Authorization") != null || path.isAuthEndpoint()) {
            return chain.proceed(request)
        }

        val token = runBlocking { tokenStore.accessToken() }
        val authed = if (token.isNullOrBlank()) {
            request
        } else {
            request.newBuilder()
                .addHeader("Authorization", "Bearer $token")
                .build()
        }
        return chain.proceed(authed)
    }
}
