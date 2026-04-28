package uz.hokimiyat.platform

import android.app.Application
import dagger.hilt.android.HiltAndroidApp
import javax.inject.Inject
import timber.log.Timber
import uz.hokimiyat.core.i18n.LocaleManager
import uz.hokimiyat.core.push.channel.NotificationChannelManager

@HiltAndroidApp
class HokimiyatApp : Application() {

    @Inject lateinit var channelManager: NotificationChannelManager
    @Inject lateinit var localeManager: LocaleManager

    override fun onCreate() {
        super.onCreate()
        if (BuildConfig.DEBUG) {
            Timber.plant(Timber.DebugTree())
        }
        // Locale must be applied before any activity inflates strings, so
        // bootstrap synchronously here (one DataStore read).
        localeManager.bootstrap(this)
        // Default channel must exist before the first push lands; per-event
        // channels get created later when feature:notifications loads policies.
        channelManager.applyDefault()
    }
}
