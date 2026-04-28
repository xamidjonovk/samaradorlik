package uz.hokimiyat.platform

import android.app.Application
import dagger.hilt.android.HiltAndroidApp
import javax.inject.Inject
import timber.log.Timber
import uz.hokimiyat.core.push.channel.NotificationChannelManager

@HiltAndroidApp
class HokimiyatApp : Application() {

    @Inject lateinit var channelManager: NotificationChannelManager

    override fun onCreate() {
        super.onCreate()
        if (BuildConfig.DEBUG) {
            Timber.plant(Timber.DebugTree())
        }
        // Default channel must exist before the first push lands; per-event
        // channels get created later when feature:notifications loads policies.
        channelManager.applyDefault()
    }
}
