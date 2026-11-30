package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.POST

/**
 * Minimal Retrofit interface for the refresh endpoint. Lives in core:network
 * because [TokenAuthenticator] needs it before the auth feature module is
 * even loaded — circular dep otherwise.
 */
interface RefreshApi {

    @POST("auth/refresh")
    suspend fun refresh(@Body body: RefreshRequest): RefreshResponse
}

@Serializable
data class RefreshRequest(
    @SerialName("refresh_token") val refreshToken: String,
    // Keep the mobile refresh TTL on rotation (matches LoginRequest.mobile).
    val mobile: Boolean = true,
)

@Serializable
data class RefreshResponse(
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String,
)
