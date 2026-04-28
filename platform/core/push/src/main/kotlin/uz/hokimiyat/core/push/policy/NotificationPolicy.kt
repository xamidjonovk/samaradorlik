package uz.hokimiyat.core.push.policy

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Mirrors mobile/src/lib/push.ts `NotificationPolicy` and the backend's
 * /api/notification-policies row shape. Kept here (not in feature:notifications)
 * so [uz.hokimiyat.core.push.channel.NotificationChannelManager] can be wired
 * without dragging the feature graph in.
 */
@Serializable
data class NotificationPolicy(
    @SerialName("event_type") val eventType: String,
    val enabled: Boolean = true,
    val priority: PushPriority = PushPriority.NORMAL,
    @SerialName("ttl_seconds") val ttlSeconds: Int = 0,
    @SerialName("android_channel_id") val androidChannelId: String? = null,
    @SerialName("ios_interruption_level") val iosInterruptionLevel: String? = null,
    @SerialName("require_biometric_unlock") val requireBiometricUnlock: Boolean = false,
    @SerialName("quiet_hours_respect") val quietHoursRespect: Boolean = false,
)

@Serializable
enum class PushPriority {
    @SerialName("high") HIGH,
    @SerialName("normal") NORMAL,
    @SerialName("low") LOW,
}
