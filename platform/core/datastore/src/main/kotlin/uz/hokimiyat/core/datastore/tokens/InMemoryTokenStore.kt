package uz.hokimiyat.core.datastore.tokens

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Volatile placeholder token store. Replaced by EncryptedSharedPreferences-backed
 * impl in projects-yjc.2.2 (P1.2). Kept here so core:network can compile end-to-end
 * before the persistent layer lands.
 */
@Singleton
class InMemoryTokenStore @Inject constructor() : TokenStore {

    private val accessState = MutableStateFlow<String?>(null)
    private val refreshState = MutableStateFlow<String?>(null)

    override val accessTokenFlow: StateFlow<String?> = accessState.asStateFlow()

    override suspend fun accessToken(): String? = accessState.value

    override suspend fun refreshToken(): String? = refreshState.value

    override suspend fun setTokens(accessToken: String, refreshToken: String) {
        accessState.value = accessToken
        refreshState.value = refreshToken
    }

    override suspend fun clear() {
        accessState.value = null
        refreshState.value = null
    }
}
