package uz.hokimiyat.core.i18n

import android.app.Activity
import android.app.Application
import android.content.Context
import android.os.Build
import android.os.Bundle
import android.os.LocaleList
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import android.app.LocaleManager as FrameworkLocaleManager

/**
 * Resolves the active locale and persists user overrides.
 *
 * Resolution order on [bootstrap]: DataStore override (BCP-47 tag) → first
 * device locale that maps to a [SupportedLocales] entry → [DEFAULT_TAG] (uz).
 *
 * Applying overrides:
 * - API 33+: call framework [FrameworkLocaleManager.setApplicationLocales]
 *   directly (bypassing [AppCompatDelegate]). MainActivity is FragmentActivity,
 *   not AppCompatActivity, so AppCompat's `syncRequestedAndStoredLocales` path
 *   never runs and `setApplicationLocales` does not propagate to the framework
 *   LocaleManager. Going to the framework directly triggers a config change
 *   the system handles end-to-end (manifest declares `android:localeConfig`).
 * - Pre-33: use [AppCompatDelegate.setApplicationLocales] for persistence and
 *   manually call [Activity.recreate] on the tracked foreground activity —
 *   AppCompat's pre-33 fallback only re-attaches contexts for AppCompatActivity.
 */
@Singleton
class LocaleManager @Inject constructor(
    @ApplicationContext private val appContext: Context,
    private val preferences: AppPreferences,
) {

    @Volatile private var foregroundActivity: Activity? = null

    /**
     * Read the override (or detect from device) and apply it synchronously so
     * the first frame already uses the correct strings. Costs one DataStore
     * read on cold start — acceptable on the application boot path.
     */
    fun bootstrap(application: Application) {
        application.registerActivityLifecycleCallbacks(LifecycleTracker())
        val override = runBlocking { storedOverride() }
        applyTag(override, recreateActivity = false)
    }

    /** Persist a new override (`null` = follow device locale) and apply it. */
    suspend fun setOverride(tag: String?) {
        val normalized = tag?.takeIf { SupportedLocales.isSupported(it) }
        preferences.setLocaleOverride(normalized)
        applyTag(normalized, recreateActivity = true)
    }

    private suspend fun storedOverride(): String? =
        preferences.localeOverride.first()?.takeIf { SupportedLocales.isSupported(it) }

    private fun detectFromDevice(): String {
        val locales = appContext.resources.configuration.locales
        for (i in 0 until locales.size()) {
            val tag = locales[i].language
            if (SupportedLocales.isSupported(tag)) return tag
        }
        return SupportedLocales.DEFAULT_TAG
    }

    private fun applyTag(tag: String?, recreateActivity: Boolean) {
        Locale.setDefault(Locale.forLanguageTag(tag ?: detectFromDevice()))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            // Empty LocaleList clears the per-app override so the framework
            // follows the system default; non-empty pins to the supplied tag.
            val list = if (tag == null) LocaleList.getEmptyLocaleList()
            else LocaleList.forLanguageTags(tag)
            appContext.getSystemService(FrameworkLocaleManager::class.java)
                ?.applicationLocales = list
        } else {
            val resolved = tag ?: detectFromDevice()
            AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(resolved))
            if (recreateActivity) {
                foregroundActivity?.recreate()
            }
        }
    }

    private inner class LifecycleTracker : Application.ActivityLifecycleCallbacks {
        override fun onActivityCreated(activity: Activity, bundle: Bundle?) = Unit
        override fun onActivityStarted(activity: Activity) = Unit
        override fun onActivityResumed(activity: Activity) {
            foregroundActivity = activity
        }

        override fun onActivityPaused(activity: Activity) {
            if (foregroundActivity === activity) foregroundActivity = null
        }

        override fun onActivityStopped(activity: Activity) = Unit
        override fun onActivitySaveInstanceState(activity: Activity, bundle: Bundle) = Unit
        override fun onActivityDestroyed(activity: Activity) = Unit
    }
}
