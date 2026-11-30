package uz.hokimiyat.core.push.notify

import android.Manifest
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.content.getSystemService
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import timber.log.Timber
import uz.hokimiyat.core.push.channel.NotificationChannelManager

/**
 * Posts a tray notification for a foreground/data-only RemoteMessage. Cold-start
 * + background message taps are routed by the platform itself when the FCM
 * `notification` block is set; the data block we attach as Intent extras is
 * what feature:notifications reads on tap to deep-link.
 *
 * `iconResId` is supplied by the host app via [PushConfig] — core:push has no
 * mipmap of its own and avoids depending on :core:designsystem.
 */
@Singleton
class NotificationDisplay @Inject constructor(
    @ApplicationContext private val context: Context,
    private val pushConfig: PushConfig,
    private val channelManager: NotificationChannelManager,
) {

    fun show(payload: PushPayload) {
        if (payload.title.isBlank() && payload.body.isBlank()) return
        if (!hasPostNotificationsPermission()) {
            Timber.tag(TAG).d("POST_NOTIFICATIONS not granted — skipping tray post")
            return
        }

        val channelId = resolveChannelId(payload.channelId, payload.data["type"])
        // Launcher icon badge count. OEMs (Samsung, Xiaomi) honour setNumber +
        // BADGE_ICON_LARGE; stock launchers fall back to a dot. Server forwards
        // total unread via the data block; if absent default to 1 so the badge
        // still increments.
        val badgeNumber = payload.data["unread"]?.toIntOrNull()
            ?: payload.data["badge"]?.toIntOrNull()
            ?: 1
        val notification = NotificationCompat.Builder(context, channelId)
            .setSmallIcon(pushConfig.smallIconResId)
            .setContentTitle(payload.title)
            .setContentText(payload.body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(payload.body))
            .setNumber(badgeNumber)
            .setBadgeIconType(NotificationCompat.BADGE_ICON_LARGE)
            .setAutoCancel(true)
            // Pre-O devices ignore channel importance; PRIORITY_MAX drives
            // heads-up there. On O+ channel importance wins, this is a no-op.
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setDefaults(NotificationCompat.DEFAULT_ALL)
            .setContentIntent(buildLaunchIntent(payload))
            .build()

        NotificationManagerCompat.from(context).notify(payload.notificationId, notification)
    }

    private fun buildLaunchIntent(payload: PushPayload): PendingIntent? {
        val intent = context.packageManager
            .getLaunchIntentForPackage(context.packageName)
            ?.apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
                payload.data.forEach { (k, v) -> putExtra(k, v) }
                action = ACTION_OPEN
            } ?: return null

        return PendingIntent.getActivity(
            context,
            payload.notificationId,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }

    // Routing precedence:
    //  1. Server-supplied android_channel_id, if it points to a registered
    //     channel (server-side policy override).
    //  2. event_type → tasks_v1 / default_v5 mapping in the channel manager
    //     (drives task.mp3 vs single.mp3 when server omits the channel id).
    //  3. default_v5 fallback.
    // On O+ posting to an unregistered channel id is silently dropped, so we
    // verify the channel exists before using it.
    private fun resolveChannelId(requested: String?, eventType: String?): String {
        val derivedFallback = channelManager.channelIdForEventType(eventType)
        if (requested.isNullOrBlank()) return derivedFallback
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return requested
        val nm = context.getSystemService<NotificationManager>() ?: return derivedFallback
        return if (nm.getNotificationChannel(requested) != null) requested else derivedFallback
    }

    private fun hasPostNotificationsPermission(): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true
        return ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS,
        ) == PackageManager.PERMISSION_GRANTED
    }

    companion object {
        const val ACTION_OPEN = "uz.hokimiyat.push.OPEN"
        private const val TAG = "PushDisplay"
    }
}

data class PushPayload(
    val notificationId: Int,
    val title: String,
    val body: String,
    val channelId: String?,
    val data: Map<String, String>,
)
