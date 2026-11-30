package uz.hokimiyat.platform

import android.app.Application
import dagger.hilt.android.HiltAndroidApp
import io.sentry.android.core.SentryAndroid
import javax.inject.Inject
import timber.log.Timber
import uz.hokimiyat.core.data.realtime.WsRepositoryBridge
import uz.hokimiyat.core.i18n.LocaleManager
import uz.hokimiyat.core.network.auth.SessionController
import uz.hokimiyat.core.push.channel.NotificationChannelManager
import uz.hokimiyat.core.websocket.client.WsSessionController
import uz.hokimiyat.platform.push.PushSessionController

@HiltAndroidApp
class HokimiyatApp : Application() {

    @Inject lateinit var channelManager: NotificationChannelManager
    @Inject lateinit var localeManager: LocaleManager
    @Inject lateinit var wsSessionController: WsSessionController
    @Inject lateinit var wsRepositoryBridge: WsRepositoryBridge
    @Inject lateinit var pushSessionController: PushSessionController
    @Inject lateinit var sessionController: SessionController

    override fun onCreate() {
        super.onCreate()
        if (BuildConfig.DEBUG) {
            Timber.plant(Timber.DebugTree())
        }
        // Sentry init — guarded on non-empty DSN so dev/CI builds with no
        // crash reporting configured stay silent (parity with mobile/sentry.ts).
        if (BuildConfig.SENTRY_DSN.isNotEmpty()) {
            SentryAndroid.init(this) { options ->
                options.dsn = BuildConfig.SENTRY_DSN
                options.environment = if (BuildConfig.DEBUG) "development" else "production"
                options.release = BuildConfig.VERSION_NAME
                options.dist = BuildConfig.VERSION_CODE.toString()
                options.isEnableAutoSessionTracking = true
                options.tracesSampleRate = 0.2
                options.isAttachStacktrace = true
            }
        }
        // Locale must be applied before any activity inflates strings, so
        // bootstrap synchronously here (one DataStore read).
        localeManager.bootstrap(this)
        // Default channel must exist before the first push lands; per-event
        // channels get created later when feature:notifications loads policies.
        channelManager.applyDefault()
        // Bind WebSocket lifecycle to userIdFlow: connect on auth-resume,
        // disconnect on logout. Process-lifetime observer; idempotent start.
        wsSessionController.start()
        // Fan WS events out to repository refreshes (task / blocker /
        // notification topics). Subscribers never tear down — the bridge is
        // a singleton by design and lives for the whole process.
        wsRepositoryBridge.start()
        // Mirror userIdFlow into the FCM device-token registry so a freshly
        // installed/updated build registers its token as soon as the cached
        // session resumes — the prior flow only registered during interactive
        // login, leaving updates without push until next login.
        pushSessionController.start()
        // Listen for refresh-failure signals so a server-side session
        // invalidation (revoked refresh token, expired session) wipes the
        // local TokenStore and lets AuthGuard route back to login.
        sessionController.start()
    }
}
