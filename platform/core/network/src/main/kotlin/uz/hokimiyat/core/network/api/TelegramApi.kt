package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST

/**
 * Telegram account linking (samaradorlik-47k, parity with the web link screen
 * and backend/app/domains/telegram/api.py).
 *
 * `init` issues a single-use deeplink bound to (current user, phone); `status`
 * is polled while the user completes the contact-share handshake inside the
 * Telegram app. The phone may be sent masked — the server normalizes it to
 * +998#########.
 */
interface TelegramApi {

    @POST("telegram/link/init")
    suspend fun init(@Body body: TelegramLinkInitRequest): TelegramLinkInitDto

    @GET("telegram/link/status")
    suspend fun status(): TelegramLinkStatusDto
}

@Serializable
data class TelegramLinkInitRequest(
    val phone: String,
)

@Serializable
data class TelegramLinkInitDto(
    val deeplink: String,
    val token: String,
    @SerialName("expires_at") val expiresAt: String,
)

@Serializable
data class TelegramLinkStatusDto(
    /** null until the user has initiated a link at least once. */
    val status: String? = null,
    val linked: Boolean = false,
    val phone: String? = null,
    @SerialName("expires_at") val expiresAt: String? = null,
)
