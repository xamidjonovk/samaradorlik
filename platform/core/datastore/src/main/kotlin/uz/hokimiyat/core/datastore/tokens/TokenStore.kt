package uz.hokimiyat.core.datastore.tokens

import kotlinx.coroutines.flow.Flow

/**
 * Persisted access + refresh tokens. Implementation is intentionally minimal
 * here — projects-yjc.2.2 (P1.2) replaces [InMemoryTokenStore] with the
 * EncryptedSharedPreferences-backed impl.
 *
 * The interface is the stable contract that core:network depends on.
 */
interface TokenStore {

    /** Hot signal of the current access token. `null` when unauthenticated. */
    val accessTokenFlow: Flow<String?>

    suspend fun accessToken(): String?

    suspend fun refreshToken(): String?

    suspend fun setTokens(accessToken: String, refreshToken: String)

    suspend fun clear()
}
