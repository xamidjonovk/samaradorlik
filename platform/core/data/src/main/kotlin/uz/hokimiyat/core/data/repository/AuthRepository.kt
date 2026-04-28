package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.serialization.json.Json
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.AuthApi
import uz.hokimiyat.core.network.api.AuthUser
import uz.hokimiyat.core.network.api.LoginRequest

/**
 * Network-only repo: auth state lives in [TokenStore] (EncryptedSharedPreferences),
 * not Room. Logout is best-effort — local clear runs even if the server call
 * fails so the user never gets stuck in a logged-in shell with stale tokens.
 */
@Singleton
class AuthRepository @Inject constructor(
    private val authApi: AuthApi,
    private val tokenStore: TokenStore,
    private val json: Json,
) {

    val accessTokenFlow: Flow<String?> = tokenStore.accessTokenFlow
    val userIdFlow: Flow<String?> = tokenStore.userIdFlow

    suspend fun login(email: String, password: String): Result<AuthUser> = resultOf {
        val session = authApi.login(LoginRequest(email = email, password = password))
        tokenStore.setTokens(session.accessToken, session.refreshToken)
        tokenStore.setUser(session.user.id, json.encodeToString(AuthUser.serializer(), session.user))
        session.user
    }

    suspend fun refreshCurrentUser(): Result<AuthUser> = resultOf {
        val user = authApi.currentUser()
        tokenStore.setUser(user.id, json.encodeToString(AuthUser.serializer(), user))
        user
    }

    suspend fun logout(): Result<Unit> = resultOf {
        try {
            authApi.logout()
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            // server-side revoke is best-effort; local wipe is the source of truth.
        }
        tokenStore.clear()
    }
}
