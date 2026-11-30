package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import uz.hokimiyat.core.common.di.IoDispatcher
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.database.HokimiyatDatabase
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.AuthApi
import uz.hokimiyat.core.network.api.AuthUser
import uz.hokimiyat.core.network.api.ChangePasswordRequest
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
    private val notificationRepository: NotificationRepository,
    private val database: HokimiyatDatabase,
    @IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) {

    val accessTokenFlow: Flow<String?> = tokenStore.accessTokenFlow
    val userIdFlow: Flow<String?> = tokenStore.userIdFlow

    /**
     * Decode the cached session user from [TokenStore]. Returns null when
     * the user JSON is absent or unparseable — feature screens guarding on
     * role should treat that as "not allowed" rather than crashing.
     */
    suspend fun currentUser(): AuthUser? {
        val raw = tokenStore.userJson() ?: return null
        return try {
            json.decodeFromString(AuthUser.serializer(), raw)
        } catch (t: Throwable) {
            if (t is CancellationException) throw t
            null
        }
    }

    suspend fun login(
        username: String,
        password: String,
        totpCode: String? = null,
    ): Result<LoginOutcome> = resultOf {
        when (val response = authApi.login(LoginRequest(username, password, totpCode))) {
            is LoginResponse.Tokens -> {
                persistSession(response.accessToken, response.refreshToken, response.user)
                LoginOutcome.Authenticated(response.user)
            }
            is LoginResponse.Setup2faRequired ->
                LoginOutcome.Needs2faSetup(response.bootstrapToken, response.expiresIn, response.user)
            is LoginResponse.PasswordChangeRequired ->
                LoginOutcome.NeedsPasswordChange(
                    response.passwordChangeToken,
                    response.expiresIn,
                    response.user,
                )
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

    suspend fun changePassword(
        passwordChangeToken: String,
        newPassword: String,
    ): Result<AuthUser> = resultOf {
        val session = authApi.changePassword(
            bearer(passwordChangeToken),
            ChangePasswordRequest(newPassword),
        )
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
        // Wipe Room before tokens — live observers (TaskList, Dashboard, etc.)
        // emit empty under the still-valid session, then nav flips to Login as
        // the token flow clears. Skipping this leaks user A's rows into the
        // next sign-in until refresh overwrites, and never deletes rows that
        // don't exist for the next user at all.
        clearLocalCache()
        notificationRepository.clearSession()
        tokenStore.clear()
    }

    private suspend fun persistSession(accessToken: String, refreshToken: String, user: AuthUser) {
        // User-switch guard: if a different account was last persisted (token
        // expired without an explicit logout, or previous logout was killed
        // mid-flight), wipe Room before the new session installs so observers
        // never see the prior user's rows under the new token.
        val previousUserId = tokenStore.userId()
        if (previousUserId != null && previousUserId != user.id) {
            clearLocalCache()
            notificationRepository.clearSession()
        }
        tokenStore.setTokens(accessToken, refreshToken)
        tokenStore.setUser(user.id, json.encodeToString(AuthUser.serializer(), user))
    }

    private suspend fun clearLocalCache() {
        withContext(ioDispatcher) { database.clearAllTables() }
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
    data class NeedsPasswordChange(
        val passwordChangeToken: String,
        val expiresInSeconds: Long,
        val user: AuthUser,
    ) : LoginOutcome
}
