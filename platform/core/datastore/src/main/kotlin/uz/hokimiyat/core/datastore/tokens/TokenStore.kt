package uz.hokimiyat.core.datastore.tokens

import kotlinx.coroutines.flow.Flow

/**
 * Persisted auth state — access/refresh tokens + cached user identity.
 * Mirrors mobile/src/lib/storage.ts (SecureStore) on the Android side via
 * EncryptedSharedPreferences (AES256-GCM keyset, AndroidKeyStore master key).
 *
 * The interface is the stable contract core:network + feature:auth depend on.
 * Decoded `User` domain type stays out of this contract — feature:auth parses
 * [userJson] when it needs the typed shape.
 */
interface TokenStore {

    /** Hot signal of the current access token. `null` when unauthenticated. */
    val accessTokenFlow: Flow<String?>

    /** Hot signal of the cached user id — drives auth-guarded routes. */
    val userIdFlow: Flow<String?>

    suspend fun accessToken(): String?

    suspend fun refreshToken(): String?

    suspend fun userId(): String?

    /** Raw JSON of the cached `User` payload, decoded by feature:auth. */
    suspend fun userJson(): String?

    suspend fun setTokens(accessToken: String, refreshToken: String)

    suspend fun setUserId(userId: String)

    suspend fun setUser(userId: String, userJson: String)

    /** Wipe access/refresh/user_id/user_json. Device registration cleared via AppPreferences. */
    suspend fun clear()
}
