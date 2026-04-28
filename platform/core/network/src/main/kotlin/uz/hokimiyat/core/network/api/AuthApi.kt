package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST

/**
 * Public auth endpoints used by feature:auth via [AuthRepository]. The internal
 * [RefreshApi] is kept separate so [TokenAuthenticator] can refresh without
 * pulling in the rest of the auth surface.
 */
interface AuthApi {

    @POST("auth/login")
    suspend fun login(@Body body: LoginRequest): AuthSession

    @POST("auth/logout")
    suspend fun logout()

    @GET("auth/me")
    suspend fun currentUser(): AuthUser
}

@Serializable
data class LoginRequest(
    val email: String,
    val password: String,
)

@Serializable
data class AuthSession(
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String,
    val user: AuthUser,
)

@Serializable
data class AuthUser(
    val id: String,
    val email: String,
    @SerialName("full_name") val fullName: String,
    val role: String,
    @SerialName("department_id") val departmentId: String? = null,
)
