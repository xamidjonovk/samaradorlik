package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.MultipartBody
import okhttp3.ResponseBody
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query
import retrofit2.http.Streaming

/**
 * Network surface for the Initiative domain. Mirrors `backend/app/domains/initiative/api.py`
 * route shape. All paths are relative to the `/v1/` base URL configured in NetworkModule.
 *
 * Scope values for [list]: `mine` (creator + shared-with-me), `all` (admin only).
 * Status filter values: `draft`, `new`, `approved`, `rejected`.
 */
interface InitiativeApi {

    /**
     * Paginated list of initiatives visible to the caller.
     * [scope] controls breadth: `mine` = own + shared-with-me (default),
     * `all` = unrestricted (admin). [status] narrows by lifecycle state.
     *
     * Backend contract: `limit` + `offset` (not `page`/`page_size`).
     * Callers pass page-based params; [InitiativeRepository.list] converts them
     * via `offset = (page - 1) * pageSize` before calling this method.
     */
    @GET("initiative/")
    suspend fun list(
        @Query("limit") limit: Int = DEFAULT_PAGE_SIZE,
        @Query("offset") offset: Int = 0,
        @Query("scope") scope: String = "mine",
        @Query("status") status: String? = null,
    ): InitiativeListDto

    /** Create a new initiative in `draft` status. Gated on `initiative:create`. */
    @POST("initiative/")
    suspend fun create(@Body body: InitiativeCreateBody): InitiativeDto

    /** `draft → new` — creator submits to their department head. */
    @POST("initiative/{id}/submit")
    suspend fun submit(@Path("id") id: String): InitiativeDto

    /**
     * `new → approved|rejected` — department head decision.
     * Gated on `initiative:approve`. [body.reason] is optional on approval,
     * recommended on rejection for the audit trail.
     */
    @POST("initiative/{id}/decide")
    suspend fun decide(
        @Path("id") id: String,
        @Body body: InitiativeDecideBody,
    ): InitiativeDto

    /**
     * Share an approved initiative as read-only with other departments or users.
     * Gated on `initiative:share`. At least one of [body.departmentIds] or
     * [body.userIds] must be non-empty.
     */
    @POST("initiative/{id}/share")
    suspend fun share(
        @Path("id") id: String,
        @Body body: InitiativeShareBody,
    ): InitiativeDto

    /**
     * Multipart file upload for an initiative. Validates per-MIME limits
     * server-side (PDF 100 MB, image 20 MB, video 500 MB). Gated on
     * `initiative:manage_files`. Returns the persisted file record.
     */
    @Multipart
    @POST("initiative/{id}/files")
    suspend fun uploadFile(
        @Path("id") id: String,
        @Part file: MultipartBody.Part,
    ): InitiativeFileDto

    /**
     * Streaming download of an initiative file. Backend routes through Bearer
     * auth; response is the raw blob with `Content-Disposition`. Pair with
     * `InitiativeRepository.downloadFile` which writes to cacheDir for
     * FileProvider sharing. Mirrors the tasks streaming download pattern.
     */
    @Streaming
    @GET("initiative/{id}/files/{fileId}")
    suspend fun downloadFile(
        @Path("id") id: String,
        @Path("fileId") fileId: String,
    ): ResponseBody

    /** Initiative KPI block for a user profile. Returns counts + approval rate + trend. */
    @GET("initiative/kpi/{userId}")
    suspend fun kpi(@Path("userId") userId: String): InitiativeKpiDto

    companion object {
        const val DEFAULT_PAGE_SIZE: Int = 20
    }
}

// ─── Paginated envelope ───────────────────────────────────────────────────────

/**
 * Wire shape for `GET /v1/initiative`. Mirrors `TaskListDto` / `NotificationListDto`
 * envelope pattern — `{items, total, page, page_size}`.
 */
@Serializable
data class InitiativeListDto(
    val items: List<InitiativeDto> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerialName("page_size") val pageSize: Int = InitiativeApi.DEFAULT_PAGE_SIZE,
)

// ─── Request bodies ───────────────────────────────────────────────────────────

/** Body for `POST /initiative`. */
@Serializable
data class InitiativeCreateBody(
    val title: String,
    val body: String? = null,
)

/**
 * Body for `POST /initiative/{id}/decide`.
 * [decision] must be `"approved"` or `"rejected"`.
 */
@Serializable
data class InitiativeDecideBody(
    val decision: String,
    val reason: String? = null,
)

/**
 * Body for `POST /initiative/{id}/share`.
 * At least one collection must be non-empty.
 */
@Serializable
data class InitiativeShareBody(
    @SerialName("department_ids") val departmentIds: List<String> = emptyList(),
    @SerialName("user_ids") val userIds: List<String> = emptyList(),
)

// ─── Response DTOs ────────────────────────────────────────────────────────────

/**
 * Full initiative record returned by detail / mutation endpoints.
 * List rows use the same shape; fields like [body] may be truncated
 * in list context (backend decides — we decode whatever arrives).
 */
@Serializable
data class InitiativeDto(
    val id: String,
    val title: String,
    val body: String? = null,
    /** Wire status string: `draft`, `new`, `approved`, `rejected`. */
    val status: String,
    @SerialName("creator_user_id") val creatorUserId: String,
    @SerialName("department_id") val departmentId: String? = null,
    /** Embedded creator reference so list rows render without extra round-trips. */
    val creator: InitiativeUserRefDto? = null,
    @SerialName("file_count") val fileCount: Int = 0,
    val files: List<InitiativeFileDto> = emptyList(),
    /** Non-null when the caller can see the shares on this initiative. */
    val shares: List<InitiativeShareDto> = emptyList(),
    @SerialName("created_at") val createdAt: String,
    @SerialName("updated_at") val updatedAt: String,
)

/** Embedded `{id, full_name}` author reference — same shape as `AuthorRefDto` on tasks. */
@Serializable
data class InitiativeUserRefDto(
    val id: String,
    @SerialName("full_name") val fullName: String,
)

/**
 * File record returned by `POST /initiative/{id}/files` and inlined on `InitiativeDto.files`.
 * Layout: `initiatives/{initiative_id}/{file_id}-{safe_name}` in the primary MINIO bucket.
 */
@Serializable
data class InitiativeFileDto(
    val id: String,
    @SerialName("initiative_id") val initiativeId: String,
    val filename: String,
    @SerialName("minio_key") val minioKey: String? = null,
    @SerialName("size_bytes") val sizeBytes: Long,
    @SerialName("content_type") val contentType: String? = null,
    @SerialName("uploaded_by") val uploadedBy: String? = null,
    @SerialName("created_at") val createdAt: String,
)

/** One share row inlined on `InitiativeDto.shares`. */
@Serializable
data class InitiativeShareDto(
    val id: String,
    @SerialName("target_department_id") val targetDepartmentId: String? = null,
    @SerialName("target_user_id") val targetUserId: String? = null,
    @SerialName("shared_by") val sharedBy: String? = null,
    @SerialName("shared_at") val sharedAt: String? = null,
)

// ─── KPI ─────────────────────────────────────────────────────────────────────

/**
 * KPI block for `GET /initiative/kpi/{userId}`.
 * Counts by status + approval rate (approved ÷ (approved + rejected)) +
 * monthly trend series. Mirrors the spec's `user_kpi` service output.
 */
@Serializable
data class InitiativeKpiDto(
    @SerialName("user_id") val userId: String,
    val total: Int = 0,
    val draft: Int = 0,
    val new: Int = 0,
    val approved: Int = 0,
    val rejected: Int = 0,
    /** Approval rate as a fraction [0.0, 1.0]. Backend computes approved ÷ (approved + rejected). */
    @SerialName("approval_rate") val approvalRate: Float = 0f,
    /** Monthly trend — list of `{month: "YYYY-MM", count: N}` entries, asc by month. */
    val trend: List<InitiativeKpiTrendDto> = emptyList(),
)

/** One month entry in the KPI trend series. */
@Serializable
data class InitiativeKpiTrendDto(
    val month: String,
    val count: Int,
)
