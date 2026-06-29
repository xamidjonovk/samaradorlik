package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.AuthUser
import uz.hokimiyat.core.network.api.DistrictApi
import uz.hokimiyat.core.network.api.DistrictDto
import uz.hokimiyat.core.network.api.PerformanceDto
import uz.hokimiyat.core.network.api.UpdateProfileRequest
import uz.hokimiyat.core.network.api.UserApi

/**
 * Self-service profile repository. Accounts are created by admins; here the user
 * only edits their own image/name/age/gender/contacts via the users/me routes.
 *
 * The cached session user in [TokenStore] is refreshed after every mutation so
 * the More-screen header reflects changes immediately. Calls are wrapped in
 * [resultOf] so callers see [Result], never raw exceptions.
 */
@Singleton
class ProfileRepository @Inject constructor(
    private val userApi: UserApi,
    private val districtApi: DistrictApi,
    private val tokenStore: TokenStore,
    private val json: Json,
) {

    /** Fetch the full current profile from the server and refresh the cache. */
    suspend fun me(): Result<AuthUser> = resultOf {
        userApi.me().also { cache(it) }
    }

    suspend fun updateProfile(body: UpdateProfileRequest): Result<AuthUser> = resultOf {
        userApi.updateProfile(body).also { cache(it) }
    }

    /**
     * @param fileName e.g. `avatar.jpg`
     * @param contentType MIME, e.g. `image/jpeg` (JPEG/PNG/WebP accepted)
     * @param bytes raw image bytes read from the picked content Uri
     */
    suspend fun uploadAvatar(
        fileName: String,
        contentType: String?,
        bytes: ByteArray,
    ): Result<AuthUser> = resultOf {
        val requestBody = bytes.toRequestBody(contentType?.toMediaTypeOrNull())
        val part = MultipartBody.Part.createFormData(
            name = "file",
            filename = fileName,
            body = requestBody,
        )
        userApi.uploadAvatar(part).also { cache(it) }
    }

    suspend fun districts(): Result<List<DistrictDto>> = resultOf {
        districtApi.list()
    }

    /** Personal performance metrics + department standing for the profile tab. */
    suspend fun performance(): Result<PerformanceDto> = resultOf {
        userApi.performance()
    }

    private suspend fun cache(user: AuthUser) {
        tokenStore.setUser(user.id, json.encodeToString(AuthUser.serializer(), user))
    }
}
