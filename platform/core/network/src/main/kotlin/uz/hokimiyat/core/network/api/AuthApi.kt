package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonContentPolymorphicSerializer
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST

/**
 * Public auth endpoints used by feature:auth via AuthRepository. The internal
 * [RefreshApi] is kept separate so [TokenAuthenticator] can refresh without
 * pulling in the rest of the auth surface.
 */
interface AuthApi {

    @POST("auth/login")
    suspend fun login(@Body body: LoginRequest): LoginResponse

    @POST("auth/logout")
    suspend fun logout()

    @GET("auth/me")
    suspend fun currentUser(): AuthUser

    /** Initiate 2FA setup. Bootstrap token (from [LoginResponse.Setup2faRequired]) authorizes the call. */
    @POST("auth/2fa/setup")
    suspend fun setup2fa(@Header("Authorization") bearer: String): Setup2faChallenge

    /** Confirm 2FA setup and return real session tokens. */
    @POST("auth/2fa/verify")
    suspend fun verify2fa(
        @Header("Authorization") bearer: String,
        @Body body: Verify2faRequest,
    ): AuthSession
}

@Serializable
data class LoginRequest(
    val username: String,
    val password: String,
    @SerialName("totp_code") val totpCode: String? = null,
)

/**
 * Discriminated union for the `/auth/login` response. The backend returns
 * either a full session (after password+TOTP succeeds) or a 2FA bootstrap
 * payload (when the user must still set up TOTP) — same `setup_2fa_required`
 * flag the mobile client uses to switch flows.
 */
@Serializable(with = LoginResponseSerializer::class)
sealed interface LoginResponse {

    @Serializable
    data class Tokens(
        @SerialName("access_token") val accessToken: String,
        @SerialName("refresh_token") val refreshToken: String,
        val user: AuthUser,
    ) : LoginResponse

    @Serializable
    data class Setup2faRequired(
        @SerialName("setup_2fa_required") val flag: Boolean = true,
        @SerialName("bootstrap_token") val bootstrapToken: String,
        @SerialName("expires_in") val expiresIn: Long,
        val user: AuthUser,
    ) : LoginResponse
}

internal object LoginResponseSerializer :
    JsonContentPolymorphicSerializer<LoginResponse>(LoginResponse::class) {
    override fun selectDeserializer(element: JsonElement) =
        when (element.jsonObject["setup_2fa_required"]?.jsonPrimitive?.boolean) {
            true -> LoginResponse.Setup2faRequired.serializer()
            else -> LoginResponse.Tokens.serializer()
        }
}

@Serializable
data class AuthSession(
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String,
    val user: AuthUser,
)

@Serializable
data class AuthUser(
    val id: String,
    val username: String,
    val email: String,
    @SerialName("full_name") val fullName: String,
    val role: String,
    @SerialName("department_id") val departmentId: String? = null,
)

@Serializable
data class Setup2faChallenge(
    @SerialName("qr_uri") val qrUri: String,
    val secret: String,
)

@Serializable
data class Verify2faRequest(
    @SerialName("totp_code") val totpCode: String,
)
