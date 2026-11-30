package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.MultipartBody
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.Part

/**
 * Retrofit interface for the Virtual Office endpoints.
 * Base URL already includes `/api/v1/`; all paths here are relative.
 *
 * POST endpoints are synchronous — they return a fully resolved
 * [VirtualOfficeSessionDto] with messages and created tasks.
 */
interface VirtualOfficeApi {

    /**
     * Upload an audio recording (m4a/aac) and receive the parsed session.
     * Multipart field name must be `file` to match the backend schema.
     */
    @Multipart
    @POST("virtual-office/sessions/audio")
    suspend fun uploadAudio(
        @Part file: MultipartBody.Part,
    ): VirtualOfficeSessionDto

    /**
     * Post a text message to the virtual office and receive the session result.
     */
    @POST("virtual-office/sessions/chat")
    suspend fun postChat(
        @Body body: VirtualOfficeChatBody,
    ): VirtualOfficeSessionDto

    /**
     * Fetch the caller's virtual office profile / state.
     */
    @GET("virtual-office/me")
    suspend fun getOffice(): VirtualOfficeDto
}

// ─────────────────────────────────────────────────────────────────────────────
// Request bodies
// ─────────────────────────────────────────────────────────────────────────────

@Serializable
data class VirtualOfficeChatBody(
    val text: String,
)

// ─────────────────────────────────────────────────────────────────────────────
// Response DTOs
// ─────────────────────────────────────────────────────────────────────────────

/**
 * A single message in the virtual-office conversation thread.
 *
 * [role] is one of `"user"`, `"kotib"`, or `"xodim"`.
 * [taskId] is non-null when the message was emitted by a task-creation action.
 */
@Serializable
data class VirtualOfficeMessageDto(
    val role: String,
    val name: String,
    val text: String,
    val ts: String,
    @SerialName("task_id") val taskId: String? = null,
)

/**
 * A task that was created as a result of the voice/chat session.
 */
@Serializable
data class VirtualOfficeTaskDto(
    val id: String,
    val title: String,
    val description: String? = null,
    val priority: String,
    @SerialName("assignee_id") val assigneeId: String? = null,
    @SerialName("assignee_name") val assigneeName: String? = null,
    val deadline: String? = null,
)

/**
 * The full session result returned by both `POST sessions/audio` and
 * `POST sessions/chat`. The endpoints are synchronous so this contains
 * the terminal state — no polling required.
 */
@Serializable
data class VirtualOfficeSessionDto(
    val id: String,
    @SerialName("source_type") val sourceType: String,
    val status: String,
    val transcript: String? = null,
    val summary: String? = null,
    @SerialName("error_message") val errorMessage: String? = null,
    val messages: List<VirtualOfficeMessageDto> = emptyList(),
    val tasks: List<VirtualOfficeTaskDto> = emptyList(),
)

/**
 * Caller's virtual-office profile returned by `GET virtual-office/me`.
 */
@Serializable
data class VirtualOfficeDto(
    val id: String,
    val name: String? = null,
    val status: String? = null,
)
