package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Path

/**
 * FCM device-token registry (parity with mobile/src/lib/push.ts +
 * backend/app/domains/notifications/api.py). The token is globally unique per
 * FCM — re-registering an existing token re-binds it to the current user, so
 * the call is safe to retry on token refresh / app update.
 */
interface DeviceApi {

    @POST("notifications/devices")
    suspend fun register(@Body body: DeviceRegisterRequest): DeviceTokenDto

    @PATCH("notifications/devices/{id}/heartbeat")
    suspend fun heartbeat(
        @Path("id") deviceId: String,
        @Body body: DeviceHeartbeatRequest,
    ): DeviceTokenDto

    @DELETE("notifications/devices/{id}")
    suspend fun unregister(@Path("id") deviceId: String)
}

@Serializable
data class DeviceRegisterRequest(
    val platform: String,
    @SerialName("fcm_token") val fcmToken: String,
    @SerialName("app_version") val appVersion: String? = null,
)

@Serializable
data class DeviceHeartbeatRequest(
    @SerialName("app_version") val appVersion: String? = null,
)

@Serializable
data class DeviceTokenDto(
    val id: String,
    @SerialName("user_id") val userId: String,
    val platform: String,
    @SerialName("app_version") val appVersion: String? = null,
)
