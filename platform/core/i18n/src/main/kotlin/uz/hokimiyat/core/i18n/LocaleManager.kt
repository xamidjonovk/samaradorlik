package uz.hokimiyat.core.i18n

import android.app.Activity
import android.app.Application
import android.content.Context
import android.os.Build
import android.os.Bundle
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.Locale
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import uz.hokimiyat.core.datastore.preferences.AppPreferences

/**
 * Resolves the active locale and persists user overrides.
 *
 * Resolution order on [bootstrap]: DataStore override (BCP-47 tag) → first
 * device locale that maps to a [SupportedLocales] entry → [DEFAULT_TAG] (uz).
 * Overrides are applied through [AppCompatDelegate.setApplicationLocales] so
 * API 33+ goes through the framework LocaleManager; below 33 we track the
 * foreground activity and call [Activity.recreate] ourselves because
 * MainActivity inherits from FragmentActivity, not AppCompatActivity, and
 * AppCompat's pre-33 fallback only re-attaches contexts for AppCompatActivity,
 * which MainActivity (FragmentActivity) is not.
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
        val tag = runBlocking { resolveActiveTag() }
        applyTag(tag, recreateActivity = false)
    }

    /** Persist a new override (`null` = follow device locale) and apply it. */
    suspend fun setOverride(tag: String?) {
        val normalized = tag?.takeIf { SupportedLocales.isSupported(it) }
        preferences.setLocaleOverride(normalized)
        val resolved = normalized ?: detectFromDevice()
        applyTag(resolved, recreateActivity = true)
    }

    private suspend fun resolveActiveTag(): String {
        val override = preferences.localeOverride.first()
        if (override != null && SupportedLocales.isSupported(override)) return override
        return detectFromDevice()
    }

    private fun detectFromDevice(): String {
        val locales = appContext.resources.configuration.locales
        for (i in 0 until locales.size()) {
            val tag = locales[i].language
            if (SupportedLocales.isSupported(tag)) return tag
        }
        return SupportedLocales.DEFAULT_TAG
    }

    private fun applyTag(tag: String, recreateActivity: Boolean) {
        Locale.setDefault(Locale.forLanguageTag(tag))
        AppCompatDelegate.setApplicationLocales(LocaleListCompat.forLanguageTags(tag))
        if (recreateActivity && Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            foregroundActivity?.recreate()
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
