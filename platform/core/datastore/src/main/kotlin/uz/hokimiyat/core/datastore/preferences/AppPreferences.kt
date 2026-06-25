package uz.hokimiyat.core.datastore.preferences

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "hokimiyat_prefs")

/**
 * Non-sensitive app preferences. Sensitive data (tokens, user JSON) lives in
 * [uz.hokimiyat.core.datastore.tokens.EncryptedTokenStore] — keep them split so
 * a DataStore migration never risks leaking auth state to logs/backups.
 *
 * Mirrors mobile/src/lib/storage.ts non-token keys: biometric_enabled,
 * push_device_id, push_fcm_token, plus the locale override consumed by
 * core:i18n's LocaleManager (projects-yjc.13.2).
 */
@Singleton
class AppPreferences @Inject constructor(
    @ApplicationContext context: Context,
) {

    private val store: DataStore<Preferences> = context.dataStore

    val biometricEnabled: Flow<Boolean> = store.data.map { it[KEY_BIOMETRIC] ?: false }
    val deviceId: Flow<String?> = store.data.map { it[KEY_DEVICE_ID] }
    val fcmToken: Flow<String?> = store.data.map { it[KEY_FCM_TOKEN] }

    /** `null` ⇒ follow device locale; otherwise a BCP-47 tag (`uz`, `en`). */
    val localeOverride: Flow<String?> = store.data.map { it[KEY_LOCALE] }

    /** `null` / unknown ⇒ system. Otherwise `light` or `dark`. */
    val themeMode: Flow<ThemeMode> = store.data.map { ThemeMode.fromTag(it[KEY_THEME]) }

    /**
     * projects-raq5: per-task last-seen comment timestamp. Stored as a flat
     * `taskId|isoInstant;...` blob to avoid pulling in a JSON dep — values are
     * opaque ISO-8601 timestamps. The list screen pairs this with each task's
     * server-side `last_comment_at` to render the "new comment" dot. Resets on
     * logout via [clearTaskCommentSeen].
     */
    val taskCommentSeen: Flow<Map<String, String>> = store.data.map {
        decodeSeenBlob(it[KEY_TASK_COMMENT_SEEN])
    }

    suspend fun setBiometricEnabled(enabled: Boolean) {
        store.edit { it[KEY_BIOMETRIC] = enabled }
    }

    suspend fun setDeviceRegistration(deviceId: String, fcmToken: String) {
        store.edit {
            it[KEY_DEVICE_ID] = deviceId
            it[KEY_FCM_TOKEN] = fcmToken
        }
    }

    suspend fun clearDeviceRegistration() {
        store.edit {
            it.remove(KEY_DEVICE_ID)
            it.remove(KEY_FCM_TOKEN)
        }
    }

    suspend fun setLocaleOverride(tag: String?) {
        store.edit {
            if (tag == null) it.remove(KEY_LOCALE) else it[KEY_LOCALE] = tag
        }
    }

    suspend fun setThemeMode(mode: ThemeMode) {
        store.edit {
            if (mode == ThemeMode.System) it.remove(KEY_THEME) else it[KEY_THEME] = mode.tag
        }
    }

    suspend fun markTaskCommentSeen(taskId: String, isoInstant: String) {
        if (taskId.isBlank()) return
        store.edit { prefs ->
            val current = decodeSeenBlob(prefs[KEY_TASK_COMMENT_SEEN]).toMutableMap()
            current[taskId] = isoInstant
            prefs[KEY_TASK_COMMENT_SEEN] = encodeSeenBlob(current)
        }
    }

    suspend fun clearTaskCommentSeen() {
        store.edit { it.remove(KEY_TASK_COMMENT_SEEN) }
    }

    private companion object {
        val KEY_BIOMETRIC = booleanPreferencesKey("biometric_enabled")
        val KEY_DEVICE_ID = stringPreferencesKey("push_device_id")
        val KEY_FCM_TOKEN = stringPreferencesKey("push_fcm_token")
        val KEY_LOCALE = stringPreferencesKey("locale_override")
        val KEY_THEME = stringPreferencesKey("theme_mode")
        val KEY_TASK_COMMENT_SEEN = stringPreferencesKey("task_comment_seen_v1")
    }
}

private fun decodeSeenBlob(raw: String?): Map<String, String> {
    if (raw.isNullOrEmpty()) return emptyMap()
    return raw.split(';')
        .asSequence()
        .mapNotNull { entry ->
            val sep = entry.indexOf('|')
            if (sep <= 0 || sep == entry.lastIndex) null
            else entry.substring(0, sep) to entry.substring(sep + 1)
        }
        .toMap()
}

private fun encodeSeenBlob(map: Map<String, String>): String =
    map.entries.joinToString(";") { (id, ts) -> "$id|$ts" }

enum class ThemeMode(val tag: String) {
    System("system"),
    Light("light"),
    Dark("dark");

    companion object {
        fun fromTag(tag: String?): ThemeMode = when (tag) {
            Light.tag -> Light
            Dark.tag -> Dark
            else -> System
        }
    }
}
