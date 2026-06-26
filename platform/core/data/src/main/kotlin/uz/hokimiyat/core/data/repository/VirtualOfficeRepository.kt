package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.VirtualOfficeChatBody
import uz.hokimiyat.core.network.api.VirtualOfficeApi
import uz.hokimiyat.core.network.api.VirtualOfficeDto
import uz.hokimiyat.core.network.api.VirtualOfficeSessionDto

/**
 * Repository for Virtual Office operations. Wraps [VirtualOfficeApi] calls
 * in [resultOf] so callers only see [Result] — never raw exceptions.
 */
@Singleton
class VirtualOfficeRepository @Inject constructor(
    private val api: VirtualOfficeApi,
) {

    /**
     * Upload a recorded audio file and return the parsed session.
     *
     * @param fileName  File name sent to the server (e.g. `"recording.m4a"`).
     * @param contentType  MIME type (e.g. `"audio/mp4"`). May be null; the
     *                     server accepts the part regardless.
     * @param bytes  Raw audio bytes read from the local cache file.
     */
    suspend fun uploadAudio(
        fileName: String,
        contentType: String?,
        bytes: ByteArray,
    ): Result<VirtualOfficeSessionDto> = resultOf {
        val requestBody = bytes.toRequestBody(contentType?.toMediaTypeOrNull())
        val part = MultipartBody.Part.createFormData(
            name = "file",
            filename = fileName,
            body = requestBody,
        )
        api.uploadAudio(part)
    }

    /**
     * Post a plain-text message and return the processed session.
     */
    suspend fun postChat(text: String): Result<VirtualOfficeSessionDto> = resultOf {
        api.postChat(VirtualOfficeChatBody(text = text))
    }

    /**
     * Fetch the caller's virtual-office profile.
     */
    suspend fun getOffice(): Result<VirtualOfficeDto> = resultOf {
        api.getOffice()
    }
}
