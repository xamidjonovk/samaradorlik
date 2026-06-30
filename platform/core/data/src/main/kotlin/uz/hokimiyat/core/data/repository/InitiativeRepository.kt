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
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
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
     */
    suspend fun list(
        page: Int = 1,
        pageSize: Int = InitiativeApi.DEFAULT_PAGE_SIZE,
        scope: String = "mine",
        status: String? = null,
    ): Result<InitiativeListDto> = resultOf {
        api.list(page = page, pageSize = pageSize, scope = scope, status = status)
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
     * Multipart upload of one attachment to an initiative. Resolves bytes from
     * [ContentResolver] on IO dispatcher to stay off the main thread.
     *
     * Per-type size limits enforced client-side before calling this:
     *   PDF  ≤ 100 MB, image ≤ 20 MB, video ≤ 500 MB
     * (Backend enforces the same gates; client-side check gives fast inline errors.)
     *
     * For large video files the caller should stream bytes in chunks — the
     * current implementation loads the whole file into a ByteArray and is only
     * safe below ~100 MB. A streaming RequestBody extension is the correct fix
     * for the 500 MB video path (tracked separately per the spec's open risk).
     */
    suspend fun uploadFile(
        initiativeId: String,
        fileUri: Uri,
    ): Result<InitiativeFileDto> = resultOf {
        val (name, contentType, bytes) = withContext(Dispatchers.IO) {
            resolveFile(fileUri)
        }
        val mediaType = contentType?.toMediaTypeOrNull()
        val part = MultipartBody.Part.createFormData(
            name = "file",
            filename = name,
            body = bytes.toRequestBody(mediaType),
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
     * Resolve display name, content-type, and raw bytes from [uri] via
     * [ContentResolver]. Must be called on a background dispatcher.
     */
    private fun resolveFile(uri: Uri): Triple<String, String?, ByteArray> {
        val resolver = context.contentResolver
        var name: String? = null
        resolver.query(uri, null, null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) {
                val idx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (idx >= 0 && !cursor.isNull(idx)) name = cursor.getString(idx)
            }
        }
        val safeName = name ?: uri.lastPathSegment ?: "file"
        val contentType = resolver.getType(uri)
        val bytes = resolver.openInputStream(uri)?.use { it.readBytes() } ?: ByteArray(0)
        return Triple(safeName, contentType, bytes)
    }

    private companion object {
        const val COPY_BUFFER = 64 * 1024
    }
}
