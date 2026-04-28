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
import uz.hokimiyat.core.network.api.LoginResponse
import uz.hokimiyat.core.network.api.Setup2faChallenge
import uz.hokimiyat.core.network.api.Verify2faRequest

/**
 * Network-only repo: auth state lives in [TokenStore] (EncryptedSharedPreferences),
 * not Room. Logout is best-effort — local clear runs even if the server call
 * fails so the user never gets stuck in a logged-in shell with stale tokens.
 *
 * Result types model the 2FA-bootstrap branch from `/auth/login` so callers
 * never have to inspect Retrofit DTOs directly.
 */
@Singleton
class AuthRepository @Inject constructor(
    private val authApi: AuthApi,
    private val tokenStore: TokenStore,
    private val json: Json,
) {

    val accessTokenFlow: Flow<String?> = tokenStore.accessTokenFlow
    val userIdFlow: Flow<String?> = tokenStore.userIdFlow

    suspend fun login(
        email: String,
        password: String,
        totpCode: String? = null,
    ): Result<LoginOutcome> = resultOf {
        when (val response = authApi.login(LoginRequest(email, password, totpCode))) {
            is LoginResponse.Tokens -> {
                persistSession(response.accessToken, response.refreshToken, response.user)
                LoginOutcome.Authenticated(response.user)
            }
            is LoginResponse.Setup2faRequired ->
                LoginOutcome.Needs2faSetup(response.bootstrapToken, response.expiresIn, response.user)
        }
    }

    suspend fun setup2fa(bootstrapToken: String): Result<Setup2faChallenge> = resultOf {
        authApi.setup2fa(bearer(bootstrapToken))
    }

    suspend fun verify2fa(bootstrapToken: String, totpCode: String): Result<AuthUser> = resultOf {
        val session = authApi.verify2fa(bearer(bootstrapToken), Verify2faRequest(totpCode))
        persistSession(session.accessToken, session.refreshToken, session.user)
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

    private suspend fun persistSession(accessToken: String, refreshToken: String, user: AuthUser) {
        tokenStore.setTokens(accessToken, refreshToken)
        tokenStore.setUser(user.id, json.encodeToString(AuthUser.serializer(), user))
    }

    private fun bearer(token: String): String = "Bearer $token"
}

sealed interface LoginOutcome {
    data class Authenticated(val user: AuthUser) : LoginOutcome
    data class Needs2faSetup(
        val bootstrapToken: String,
        val expiresInSeconds: Long,
        val user: AuthUser,
    ) : LoginOutcome
}
