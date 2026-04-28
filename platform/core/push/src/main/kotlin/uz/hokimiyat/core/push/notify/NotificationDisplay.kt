package uz.hokimiyat.core.push.notify

import android.Manifest
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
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
) {

    fun show(payload: PushPayload) {
        if (payload.title.isBlank() && payload.body.isBlank()) return
        if (!hasPostNotificationsPermission()) {
            Timber.tag(TAG).d("POST_NOTIFICATIONS not granted — skipping tray post")
            return
        }

        val channelId = payload.channelId ?: NotificationChannelManager.DEFAULT_CHANNEL_ID
        val notification = NotificationCompat.Builder(context, channelId)
            .setSmallIcon(pushConfig.smallIconResId)
            .setContentTitle(payload.title)
            .setContentText(payload.body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(payload.body))
            .setAutoCancel(true)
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
