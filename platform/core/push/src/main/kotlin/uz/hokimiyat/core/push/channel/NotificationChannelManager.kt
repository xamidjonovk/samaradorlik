package uz.hokimiyat.core.push.channel

import android.app.NotificationChannel
import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.media.AudioAttributes
import android.net.Uri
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
 * Sound routing:
 *   default_v5 → single.mp3 — manual broadcasts + FCM SDK fallback
 *   tasks_v1   → task.mp3   — task / deadline / blocker / comment events
 */
@Singleton
class NotificationChannelManager @Inject constructor(
    @ApplicationContext private val context: Context,
) {

    fun applyDefault() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = context.getSystemService<NotificationManager>() ?: return
        nm.createNotificationChannel(buildChannelById(DEFAULT_CHANNEL_ID, "General", PushPriority.HIGH))
        nm.createNotificationChannel(buildChannelById(TASKS_CHANNEL_ID, "Tasks", PushPriority.HIGH))
        nm.createNotificationChannel(buildChannelById(DEADLINE_CHANNEL_ID, "Deadlines", PushPriority.HIGH))
        nm.createNotificationChannel(buildChannelById(BLOCKER_CHANNEL_ID, "Blockers", PushPriority.HIGH))
        nm.createNotificationChannel(buildChannelById(APPROVAL_CHANNEL_ID, "Approvals", PushPriority.HIGH))
        nm.createNotificationChannel(buildChannelById(DIGEST_CHANNEL_ID, "Digests", PushPriority.NORMAL))
        // Drop legacy channels left over from previous sound versions so they
        // don't clutter the per-app notification settings list.
        LEGACY_CHANNEL_IDS.forEach { runCatching { nm.deleteNotificationChannel(it) } }
    }

    fun applyPolicies(policies: List<NotificationPolicy>) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = context.getSystemService<NotificationManager>() ?: return

        applyDefault()
        val seen = mutableSetOf(DEFAULT_CHANNEL_ID, TASKS_CHANNEL_ID)
        for (policy in policies) {
            val id = policy.androidChannelId?.takeIf { it.isNotBlank() }
                ?: policy.eventType.takeIf { it.isNotBlank() }
                ?: continue
            if (!seen.add(id)) continue
            nm.createNotificationChannel(buildChannelById(id, policy.eventType, policy.priority))
        }
    }

    /**
     * Picks the channel id for an event_type when the server didn't include
     * `android_channel_id`. Mirrors the routing in `applyDefault` so a freshly
     * arrived task push lands on tasks_v1 (task.mp3) even when policies haven't
     * been fetched yet.
     */
    fun channelIdForEventType(eventType: String?): String =
        if (isTaskRelated(eventType)) TASKS_CHANNEL_ID else DEFAULT_CHANNEL_ID

    @RequiresApi(Build.VERSION_CODES.O)
    private fun buildChannelById(
        id: String,
        name: String,
        priority: PushPriority,
    ): NotificationChannel = NotificationChannel(
        id,
        name,
        importanceFor(priority),
    ).apply {
        enableVibration(true)
        if (priority == PushPriority.HIGH) {
            vibrationPattern = HIGH_VIBRATION_PATTERN
            lockscreenVisibility = Notification.VISIBILITY_PUBLIC
            enableLights(true)
        }
        setShowBadge(true)
        setSound(soundUriFor(id), CUSTOM_SOUND_ATTRS)
    }

    // android.resource://<pkg>/raw/<name> resolves at runtime against the host
    // app's resources, so :core:push doesn't need an `R.raw` import. Files live
    // at app/src/main/res/raw/{single.mp3,task.mp3}.
    private fun soundUriFor(channelId: String): Uri {
        val name = if (channelId == TASKS_CHANNEL_ID || isTaskRelated(channelId)) {
            SOUND_TASK
        } else {
            SOUND_SINGLE
        }
        return Uri.parse("android.resource://${context.packageName}/raw/$name")
    }

    @RequiresApi(Build.VERSION_CODES.O)
    private fun importanceFor(priority: PushPriority): Int = when (priority) {
        PushPriority.HIGH -> NotificationManager.IMPORTANCE_HIGH
        PushPriority.LOW -> NotificationManager.IMPORTANCE_LOW
        PushPriority.NORMAL -> NotificationManager.IMPORTANCE_DEFAULT
    }

    companion object {
        // Default channel — single.mp3. Used for manual broadcasts and as the
        // FCM SDK fallback when server omits android_channel_id. Must match
        // the `default_notification_channel_id` string resource in :app.
        const val DEFAULT_CHANNEL_ID = "default_v5"

        // Tasks channel — task.mp3. Routed for task_*, deadline_*, blocker_*,
        // new_comment events. Backend may set policy.android_channel_id to
        // this value to drive killed-state task pushes through here.
        const val TASKS_CHANNEL_ID = "tasks_v1"

        // Per-domain channels — IDs match backend NotificationPolicy.android_channel_id
        // values (deadline_v1, blocker_v1, approval_v1, digest_v1). Singular form
        // is required so the deadline_/blocker_ prefix matchers in isTaskRelated
        // continue to route them through task.mp3.
        const val DEADLINE_CHANNEL_ID = "deadline_v1"
        const val BLOCKER_CHANNEL_ID = "blocker_v1"
        const val APPROVAL_CHANNEL_ID = "approval_v1"
        const val DIGEST_CHANNEL_ID = "digest_v1"

        private const val SOUND_SINGLE = "single"
        private const val SOUND_TASK = "task"

        private val LEGACY_CHANNEL_IDS = listOf("default_v2", "default_v3", "default_v4")

        private val TASK_EVENT_PREFIXES = listOf(
            "task_", "task.", "deadline_", "deadline.", "blocker_", "blocker.",
        )
        private val TASK_EVENT_EXACT = setOf("new_comment")

        private val HIGH_VIBRATION_PATTERN = longArrayOf(0L, 250L, 200L, 250L)

        @RequiresApi(Build.VERSION_CODES.O)
        private val CUSTOM_SOUND_ATTRS: AudioAttributes = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_NOTIFICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build()

        private fun isTaskRelated(eventType: String?): Boolean {
            if (eventType.isNullOrBlank()) return false
            if (eventType in TASK_EVENT_EXACT) return true
            return TASK_EVENT_PREFIXES.any { eventType.startsWith(it) }
        }
    }
}
