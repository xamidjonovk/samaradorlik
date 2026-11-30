package uz.hokimiyat.core.push.service

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import kotlin.math.abs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import timber.log.Timber
import uz.hokimiyat.core.common.coroutine.ApplicationScope
import uz.hokimiyat.core.push.cache.PushNotificationCacheWriter
import uz.hokimiyat.core.push.notify.NotificationDisplay
import uz.hokimiyat.core.push.notify.PushPayload
import uz.hokimiyat.core.push.token.FcmTokenSink

/**
 * FCM entrypoint. Mirrors mobile/src/lib/push.ts `attachPushListeners`:
 *  - inserts the message into the local notifications cache (parity with the
 *    React Query invalidation on web)
 *  - posts a tray notification via [NotificationDisplay] using the channel id
 *    from the data payload (or the default channel)
 *  - delegates token-refresh re-registration to [FcmTokenSink] so this module
 *    doesn't depend on the network/devices API directly
 */
@AndroidEntryPoint
class HokimiyatMessagingService : FirebaseMessagingService() {

    @Inject lateinit var display: NotificationDisplay
    @Inject lateinit var cache: PushNotificationCacheWriter
    @Inject lateinit var tokenSink: FcmTokenSink

    @Inject @field:ApplicationScope lateinit var appScope: CoroutineScope

    override fun onMessageReceived(message: RemoteMessage) {
        val data = message.data
        val title = message.notification?.title ?: data["title"].orEmpty()
        val body = message.notification?.body ?: data["body"].orEmpty()
        val type = data["type"].orEmpty()
        val channelId = data["android_channel_id"]

        // Block until the Room write + badge bump finish. Firing it through
        // appScope.launch lost work when the user closed the app: FCM wakes a
        // short-lived process for onMessageReceived, returning here lets the
        // OS reclaim it before the suspend fn runs, and the next app open saw
        // a Room row missing — badge stayed at the pre-push count. The write
        // is a single Room insert + StateFlow update; well inside the ~10s
        // FirebaseMessagingService budget.
        runBlocking {
            runCatching {
                cache.cache(
                    // Prefer the server-side Notification.id forwarded in the
                    // data block — it matches the row id the inbox fetch later
                    // upserts so push-vs-fetch converge on a single Room row.
                    // Falls back to FCM's messageId if a sender didn't include
                    // `data.id` (deadline reminders / weekly digest paths).
                    messageId = data["id"] ?: message.messageId,
                    type = type,
                    title = title,
                    body = body,
                    data = data,
                )
            }.onFailure { Timber.tag(TAG).w(it, "cache write failed") }
        }

        display.show(
            PushPayload(
                notificationId = stableId(message.messageId, data),
                title = title,
                body = body,
                channelId = channelId,
                data = data,
            ),
        )
    }

    override fun onNewToken(token: String) {
        appScope.launch {
            runCatching { tokenSink.onToken(token) }
                .onFailure { Timber.tag(TAG).w(it, "token refresh dispatch failed") }
        }
    }

    private fun stableId(messageId: String?, data: Map<String, String>): Int {
        // Match cache.cache's id precedence: server uuid first, FCM messageId
        // second. Keeps the tray entry id in lockstep with the Room row id so
        // a redelivered FCM message replaces the existing tray entry instead
        // of stacking a duplicate.
        val key = data["id"] ?: messageId ?: return System.currentTimeMillis().toInt()
        return abs(key.hashCode())
    }

    private companion object {
        const val TAG = "PushService"
    }
}
