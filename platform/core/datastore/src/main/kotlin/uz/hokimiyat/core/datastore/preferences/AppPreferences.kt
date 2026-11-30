package uz.hokimiyat.core.datastore.preferences

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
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

    // ─── UI / theme customization (see core:designsystem UiCustomization) ──────
    // Stored as primitives here so this module keeps zero UI dependencies; the
    // app-layer SettingsViewModel assembles them into a UiCustomization.
    val uiFontScale: Flow<Float> = store.data.map { it[KEY_UI_FONT_SCALE] ?: 1f }
    val uiRadiusScale: Flow<Float> = store.data.map { it[KEY_UI_RADIUS_SCALE] ?: 1f }
    // Per-role weight tags (null ⇒ role default).
    val uiWeightHeaders: Flow<String?> = store.data.map { it[KEY_UI_W_HEADERS] }
    val uiWeightTitles: Flow<String?> = store.data.map { it[KEY_UI_W_TITLES] }
    val uiWeightContext: Flow<String?> = store.data.map { it[KEY_UI_W_CONTEXT] }
    val uiWeightBadges: Flow<String?> = store.data.map { it[KEY_UI_W_BADGES] }
    val uiWeightTimes: Flow<String?> = store.data.map { it[KEY_UI_W_TIMES] }
    val uiAccent: Flow<String?> = store.data.map { it[KEY_UI_ACCENT] }
    val uiSurface: Flow<String?> = store.data.map { it[KEY_UI_SURFACE] }
    val uiBorderScale: Flow<Float> = store.data.map { it[KEY_UI_BORDER_SCALE] ?: 1f }
    val uiBorder: Flow<String?> = store.data.map { it[KEY_UI_BORDER] }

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

    suspend fun setUiFontScale(scale: Float) {
        store.edit { it[KEY_UI_FONT_SCALE] = scale }
    }

    suspend fun setUiWeight(role: String, tag: String) {
        val key = when (role) {
            "headers" -> KEY_UI_W_HEADERS
            "titles" -> KEY_UI_W_TITLES
            "context" -> KEY_UI_W_CONTEXT
            "badges" -> KEY_UI_W_BADGES
            "times" -> KEY_UI_W_TIMES
            else -> return
        }
        store.edit { it[key] = tag }
    }

    suspend fun setUiRadiusScale(scale: Float) {
        store.edit { it[KEY_UI_RADIUS_SCALE] = scale }
    }

    suspend fun setUiAccent(tag: String) {
        store.edit { it[KEY_UI_ACCENT] = tag }
    }

    suspend fun setUiSurface(tag: String) {
        store.edit { it[KEY_UI_SURFACE] = tag }
    }

    suspend fun setUiBorderScale(scale: Float) {
        store.edit { it[KEY_UI_BORDER_SCALE] = scale }
    }

    suspend fun setUiBorder(tag: String) {
        store.edit { it[KEY_UI_BORDER] = tag }
    }

    /** Reset every UI/theme customization key back to the design defaults. */
    suspend fun resetUiCustomization() {
        store.edit {
            it.remove(KEY_UI_FONT_SCALE)
            it.remove(KEY_UI_W_HEADERS)
            it.remove(KEY_UI_W_TITLES)
            it.remove(KEY_UI_W_CONTEXT)
            it.remove(KEY_UI_W_BADGES)
            it.remove(KEY_UI_W_TIMES)
            it.remove(KEY_UI_RADIUS_SCALE)
            it.remove(KEY_UI_ACCENT)
            it.remove(KEY_UI_SURFACE)
            it.remove(KEY_UI_BORDER_SCALE)
            it.remove(KEY_UI_BORDER)
        }
    }

    private companion object {
        val KEY_BIOMETRIC = booleanPreferencesKey("biometric_enabled")
        val KEY_DEVICE_ID = stringPreferencesKey("push_device_id")
        val KEY_FCM_TOKEN = stringPreferencesKey("push_fcm_token")
        val KEY_LOCALE = stringPreferencesKey("locale_override")
        val KEY_THEME = stringPreferencesKey("theme_mode")
        val KEY_TASK_COMMENT_SEEN = stringPreferencesKey("task_comment_seen_v1")
        val KEY_UI_FONT_SCALE = floatPreferencesKey("ui_font_scale")
        val KEY_UI_RADIUS_SCALE = floatPreferencesKey("ui_radius_scale")
        val KEY_UI_W_HEADERS = stringPreferencesKey("ui_w_headers")
        val KEY_UI_W_TITLES = stringPreferencesKey("ui_w_titles")
        val KEY_UI_W_CONTEXT = stringPreferencesKey("ui_w_context")
        val KEY_UI_W_BADGES = stringPreferencesKey("ui_w_badges")
        val KEY_UI_W_TIMES = stringPreferencesKey("ui_w_times")
        val KEY_UI_ACCENT = stringPreferencesKey("ui_accent")
        val KEY_UI_SURFACE = stringPreferencesKey("ui_surface")
        val KEY_UI_BORDER_SCALE = floatPreferencesKey("ui_border_scale")
        val KEY_UI_BORDER = stringPreferencesKey("ui_border")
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
