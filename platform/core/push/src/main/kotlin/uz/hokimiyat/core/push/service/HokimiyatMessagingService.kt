package uz.hokimiyat.core.push.service

import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject
import kotlin.math.abs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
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

        appScope.launch {
            runCatching {
                cache.cache(
                    messageId = message.messageId ?: data["id"],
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
        val key = messageId ?: data["id"] ?: return System.currentTimeMillis().toInt()
        return abs(key.hashCode())
    }

    private companion object {
        const val TAG = "PushService"
    }
}
