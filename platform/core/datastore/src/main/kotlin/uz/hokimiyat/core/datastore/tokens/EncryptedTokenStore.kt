package uz.hokimiyat.core.datastore.tokens

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * EncryptedSharedPreferences-backed [TokenStore]. AES256-SIV for keys + AES256-GCM
 * for values; the master key is bound to the AndroidKeyStore so the file on disk
 * is meaningless without the device.
 *
 * StateFlows shadow the persisted values so consumers (AuthInterceptor,
 * navigation guards) can react to login/logout without polling. Disk and flow
 * are updated together under a [mutex] — readers always see consistent state.
 */
@Singleton
class EncryptedTokenStore @Inject constructor(
    @ApplicationContext private val context: Context,
) : TokenStore {

    private val prefs: SharedPreferences by lazy { createPrefs(context) }
    private val mutex = Mutex()

    private val accessState by lazy { MutableStateFlow(prefs.getString(KEY_ACCESS, null)) }
    private val userIdState by lazy { MutableStateFlow(prefs.getString(KEY_USER_ID, null)) }

    override val accessTokenFlow: StateFlow<String?> get() = accessState.asStateFlow()
    override val userIdFlow: StateFlow<String?> get() = userIdState.asStateFlow()

    override suspend fun accessToken(): String? = accessState.value

    override suspend fun refreshToken(): String? = prefs.getString(KEY_REFRESH, null)

    override suspend fun userId(): String? = userIdState.value

    override suspend fun userJson(): String? = prefs.getString(KEY_USER_JSON, null)

    override suspend fun setTokens(accessToken: String, refreshToken: String) {
        mutex.withLock {
            prefs.edit()
                .putString(KEY_ACCESS, accessToken)
                .putString(KEY_REFRESH, refreshToken)
                .apply()
            accessState.value = accessToken
        }
    }

    override suspend fun setUserId(userId: String) {
        mutex.withLock {
            prefs.edit().putString(KEY_USER_ID, userId).apply()
            userIdState.value = userId
        }
    }

    override suspend fun setUser(userId: String, userJson: String) {
        mutex.withLock {
            prefs.edit()
                .putString(KEY_USER_ID, userId)
                .putString(KEY_USER_JSON, userJson)
                .apply()
            userIdState.value = userId
        }
    }

    override suspend fun clear() {
        mutex.withLock {
            prefs.edit()
                .remove(KEY_ACCESS)
                .remove(KEY_REFRESH)
                .remove(KEY_USER_ID)
                .remove(KEY_USER_JSON)
                .apply()
            accessState.value = null
            userIdState.value = null
        }
    }

    private companion object {
        const val FILE_NAME = "hokimiyat_secure_tokens"

        const val KEY_ACCESS = "access_token"
        const val KEY_REFRESH = "refresh_token"
        const val KEY_USER_ID = "user_id"
        const val KEY_USER_JSON = "user"

        fun createPrefs(context: Context): SharedPreferences {
            val masterKey = MasterKey.Builder(context)
                .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
                .build()
            return EncryptedSharedPreferences.create(
                context,
                FILE_NAME,
                masterKey,
                EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
                EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
            )
        }
    }
}
