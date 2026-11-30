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

    /**
     * Exchange an admin-issued temp password for a permanent one. The
     * password-change token from [LoginResponse.PasswordChangeRequired]
     * authorizes the call; success returns the real session tokens.
     */
    @POST("auth/change-password")
    suspend fun changePassword(
        @Header("Authorization") bearer: String,
        @Body body: ChangePasswordRequest,
    ): AuthSession
}

@Serializable
data class LoginRequest(
    val username: String,
    val password: String,
    @SerialName("totp_code") val totpCode: String? = null,
    // Always true from the mobile client — backend grants the longer mobile
    // refresh TTL (token_policy.mobile_refresh_ttl_days).
    val mobile: Boolean = true,
)

/**
 * Discriminated union for the `/auth/login` response. Backend returns one of:
 * - a full session (password + TOTP succeeded),
 * - a 2FA bootstrap payload (`setup_2fa_required`, user must set up TOTP),
 * - a password-change handoff (`must_change_password`, admin issued a temp
 *   password and the user must replace it before any further API access).
 *
 * Same flags the frontend uses to switch flows.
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

    @Serializable
    data class PasswordChangeRequired(
        @SerialName("must_change_password") val flag: Boolean = true,
        @SerialName("password_change_token") val passwordChangeToken: String,
        @SerialName("expires_in") val expiresIn: Long,
        val user: AuthUser,
    ) : LoginResponse
}

internal object LoginResponseSerializer :
    JsonContentPolymorphicSerializer<LoginResponse>(LoginResponse::class) {
    override fun selectDeserializer(element: JsonElement) = when {
        element.jsonObject["setup_2fa_required"]?.jsonPrimitive?.boolean == true ->
            LoginResponse.Setup2faRequired.serializer()
        element.jsonObject["must_change_password"]?.jsonPrimitive?.boolean == true ->
            LoginResponse.PasswordChangeRequired.serializer()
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
    // Self-service profile fields (from GET users/me / PATCH users/me/profile).
    // All nullable so login payloads that omit them still decode.
    val phone: String? = null,
    @SerialName("birth_date") val birthDate: String? = null,
    val age: Int? = null,
    val gender: String? = null,
    val telegram: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    @SerialName("address_district_id") val addressDistrictId: String? = null,
    @SerialName("address_line") val addressLine: String? = null,
    // Whether the account is bound to a Telegram account (derived server-side
    // from users.telegram_user_id). Distinct from `telegram` above, which is
    // free-text contact info. Drives the post-login link gate; defaults false
    // so payloads from an older API still decode (samaradorlik-qdt.2).
    @SerialName("telegram_linked") val telegramLinked: Boolean = false,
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

@Serializable
data class ChangePasswordRequest(
    @SerialName("new_password") val newPassword: String,
)
