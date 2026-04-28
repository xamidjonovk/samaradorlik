package uz.hokimiyat.core.push.channel

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.core.content.getSystemService
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton
import uz.hokimiyat.core.push.policy.NotificationPolicy
import uz.hokimiyat.core.push.policy.PushPriority

/**
 * Channel-ID versioning: Android caches a channel's sound/importance at first
 * creation — editing it via createNotificationChannel after that is a no-op.
 * To change sound or importance, BUMP the `_vN` suffix on the channel ID so a
 * fresh channel is registered. Backend NotificationPolicy.android_channel_id
 * must stay in sync — older suffixes will keep firing the legacy channel.
 *
 * Mirrors mobile/src/lib/push.ts `applyAndroidChannels`.
 */
@Singleton
class NotificationChannelManager @Inject constructor(
    @ApplicationContext private val context: Context,
) {

    fun applyDefault() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = context.getSystemService<NotificationManager>() ?: return
        nm.createNotificationChannel(buildDefaultChannel())
    }

    fun applyPolicies(policies: List<NotificationPolicy>) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = context.getSystemService<NotificationManager>() ?: return

        val seen = mutableSetOf(DEFAULT_CHANNEL_ID)
        nm.createNotificationChannel(buildDefaultChannel())

        for (policy in policies) {
            val id = policy.androidChannelId?.takeIf { it.isNotBlank() }
                ?: policy.eventType.takeIf { it.isNotBlank() }
                ?: continue
            if (!seen.add(id)) continue
            nm.createNotificationChannel(
                buildChannel(id, policy.eventType, policy.priority),
            )
        }
    }

    @RequiresApi(Build.VERSION_CODES.O)
    private fun buildDefaultChannel(): NotificationChannel = NotificationChannel(
        DEFAULT_CHANNEL_ID,
        "General",
        NotificationManager.IMPORTANCE_DEFAULT,
    ).apply { enableVibration(true) }

    @RequiresApi(Build.VERSION_CODES.O)
    private fun buildChannel(
        id: String,
        name: String,
        priority: PushPriority,
    ): NotificationChannel = NotificationChannel(
        id,
        name,
        importanceFor(priority),
    ).apply { enableVibration(true) }

    @RequiresApi(Build.VERSION_CODES.O)
    private fun importanceFor(priority: PushPriority): Int = when (priority) {
        PushPriority.HIGH -> NotificationManager.IMPORTANCE_HIGH
        PushPriority.LOW -> NotificationManager.IMPORTANCE_LOW
        PushPriority.NORMAL -> NotificationManager.IMPORTANCE_DEFAULT
    }

    companion object {
        const val DEFAULT_CHANNEL_ID = "default_v2"
    }
}
