package uz.hokimiyat.core.data.repository

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import uz.hokimiyat.core.network.util.InputStreamRequestBody
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.InitiativeApi
import uz.hokimiyat.core.network.api.InitiativeCreateBody
import uz.hokimiyat.core.network.api.InitiativeDecideBody
import uz.hokimiyat.core.network.api.InitiativeDto
import uz.hokimiyat.core.network.api.InitiativeFileDto
import uz.hokimiyat.core.network.api.InitiativeKpiDto
import uz.hokimiyat.core.network.api.InitiativeListDto
import uz.hokimiyat.core.network.api.InitiativeShareBody

/**
 * Single-source-of-truth for the Initiative domain on the platform layer.
 * Wraps [InitiativeApi] with [Result] error handling, multipart upload
 * from [ContentResolver] bytes, and streaming download → cacheDir for
 * FileProvider sharing.
 *
 * No Room caching: initiatives are fetched fresh on each screen visit to
 * guarantee status accuracy (status machine mutations invalidate quickly).
 * This is consistent with the VirtualOffice and Reports repositories.
 */
@Singleton
class InitiativeRepository @Inject constructor(
    private val api: InitiativeApi,
    @ApplicationContext private val context: Context,
) {

    // ─── List ─────────────────────────────────────────────────────────────────

    /**
     * Paginated list of initiatives visible to the caller.
     * [scope]: `mine` (own + shared-with-me, default) or `all` (admin).
     * [status]: optional wire-string filter (`draft`, `new`, `approved`, `rejected`).
     *
     * Converts page-based params to the backend's `limit`/`offset` contract:
     * `limit = pageSize`, `offset = (page - 1) * pageSize`.
     */
    suspend fun list(
        page: Int = 1,
        pageSize: Int = InitiativeApi.DEFAULT_PAGE_SIZE,
        scope: String = "mine",
        status: String? = null,
    ): Result<InitiativeListDto> = resultOf {
        api.list(
            limit = pageSize,
            offset = (page - 1) * pageSize,
            scope = scope,
            status = status,
        )
    }

    // ─── Create ───────────────────────────────────────────────────────────────

    /** Create a new initiative in `draft` status. Gated on `initiative:create`. */
    suspend fun create(title: String, body: String?): Result<InitiativeDto> = resultOf {
        api.create(InitiativeCreateBody(title = title, body = body?.takeIf { it.isNotBlank() }))
    }

    // ─── Status transitions ───────────────────────────────────────────────────

    /** `draft → new`: creator submits to their department head. */
    suspend fun submit(id: String): Result<InitiativeDto> = resultOf {
        api.submit(id)
    }

    /**
     * `new → approved|rejected`: department head decision.
     * [decision] must be `"approved"` or `"rejected"`.
     */
    suspend fun decide(
        id: String,
        decision: String,
        reason: String? = null,
    ): Result<InitiativeDto> = resultOf {
        api.decide(id, InitiativeDecideBody(decision = decision, reason = reason?.takeIf { it.isNotBlank() }))
    }

    // ─── Sharing ──────────────────────────────────────────────────────────────

    /**
     * Share an approved initiative read-only with other departments or users.
     * At least one of [departmentIds] / [userIds] must be non-empty.
     */
    suspend fun share(
        id: String,
        departmentIds: List<String> = emptyList(),
        userIds: List<String> = emptyList(),
    ): Result<InitiativeDto> = resultOf {
        api.share(id, InitiativeShareBody(departmentIds = departmentIds, userIds = userIds))
    }

    // ─── Files ────────────────────────────────────────────────────────────────

    /**
     * Multipart upload of one attachment to an initiative. Streams bytes from
     * [ContentResolver] in 64 KB chunks via [InputStreamRequestBody] so heap
     * usage stays flat regardless of file size — safe for 500 MB video uploads.
     *
     * Per-type size limits enforced client-side before calling this:
     *   PDF  ≤ 100 MB, image ≤ 20 MB, video ≤ 500 MB
     * (Backend enforces the same gates; client-side check gives fast inline errors.)
     */
    suspend fun uploadFile(
        initiativeId: String,
        fileUri: Uri,
    ): Result<InitiativeFileDto> = resultOf {
        val (name, requestBody) = withContext(Dispatchers.IO) {
            resolveFile(fileUri)
        }
        val part = MultipartBody.Part.createFormData(
            name = "file",
            filename = name,
            body = requestBody,
        )
        api.uploadFile(id = initiativeId, file = part)
    }

    /**
     * Stream an initiative file to `cacheDir/initiative/<initiativeId>/<fileId>-<name>`
     * for FileProvider sharing. Uses a fixed 64 KB copy buffer so heap stays
     * flat even for large files (mirrors [TaskRepository.downloadAttachment]).
     */
    suspend fun downloadFile(
        initiativeId: String,
        fileId: String,
        fileName: String,
    ): Result<File> = resultOf {
        val dir = File(context.cacheDir, "initiative/$initiativeId").apply { mkdirs() }
        val safeName = fileName.replace(Regex("""[/\\\s]"""), "_").take(120)
        val out = File(dir, "$fileId-$safeName")
        val body = api.downloadFile(id = initiativeId, fileId = fileId)
        body.use { rb ->
            rb.byteStream().use { input ->
                out.outputStream().use { output ->
                    input.copyTo(output, bufferSize = COPY_BUFFER)
                }
            }
        }
        out
    }

    // ─── KPI ──────────────────────────────────────────────────────────────────

    /** Initiative KPI block for a user profile page. */
    suspend fun kpi(userId: String): Result<InitiativeKpiDto> = resultOf {
        api.kpi(userId)
    }

    // ─── Internal helpers ─────────────────────────────────────────────────────

    /**
     * Resolve display name and a streaming [InputStreamRequestBody] from [uri] via
     * [ContentResolver]. Must be called on a background dispatcher.
     *
     * The returned [RequestBody] reads from [ContentResolver.openInputStream] in
     * 64 KB chunks so heap usage stays flat for 500 MB video files.
     * [OpenableColumns.SIZE] is used for `Content-Length` when available (-1 otherwise).
     */
    private fun resolveFile(uri: Uri): Pair<String, InputStreamRequestBody> {
        val resolver = context.contentResolver
        var name: String? = null
        var size: Long = -1L
        resolver.query(uri, null, null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) {
                val nameIdx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (nameIdx >= 0 && !cursor.isNull(nameIdx)) name = cursor.getString(nameIdx)
                val sizeIdx = cursor.getColumnIndex(OpenableColumns.SIZE)
                if (sizeIdx >= 0 && !cursor.isNull(sizeIdx)) size = cursor.getLong(sizeIdx)
            }
        }
        val safeName = name ?: uri.lastPathSegment ?: "file"
        val mediaType: MediaType? = resolver.getType(uri)?.toMediaTypeOrNull()
        val requestBody = InputStreamRequestBody(
            mediaType = mediaType,
            contentLength = size,
            streamProvider = {
                resolver.openInputStream(uri)
                    ?: error("ContentResolver returned null stream for $uri")
            },
        )
        return Pair(safeName, requestBody)
    }

    private companion object {
        const val COPY_BUFFER = 64 * 1024
    }
}
