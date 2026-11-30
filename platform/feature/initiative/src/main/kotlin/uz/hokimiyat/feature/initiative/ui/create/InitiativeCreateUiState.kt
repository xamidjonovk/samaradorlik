package uz.hokimiyat.feature.initiative.ui.create

import uz.hokimiyat.core.common.error.AppError

/** Screen state for [InitiativeCreateScreen]. */
data class InitiativeCreateUiState(
    val title: String = "",
    val body: String = "",
    val titleError: TitleError? = null,
    val isSubmitting: Boolean = false,
    val submitError: AppError? = null,
    /** Non-null after a successful create; the Route navigates to detail then clears. */
    val createdId: String? = null,
    // ─── File picker ──────────────────────────────────────────────────────────
    val pendingFiles: List<PendingInitiativeFile> = emptyList(),
    val uploadingFileUri: String? = null,
    val fileError: String? = null,
)

enum class TitleError { TooShort }

/** A file the user picked, awaiting upload after the initiative is created. */
data class PendingInitiativeFile(
    val uri: String,
    val name: String,
    val sizeBytes: Long,
    val contentType: String?,
)

// Per-MIME client-side size limits from the spec.
const val INITIATIVE_LIMIT_PDF_BYTES: Long = 100L * 1024 * 1024      // 100 MB
const val INITIATIVE_LIMIT_IMAGE_BYTES: Long = 20L * 1024 * 1024     //  20 MB
const val INITIATIVE_LIMIT_VIDEO_BYTES: Long = 500L * 1024 * 1024    // 500 MB

/** Returns null if [contentType] is within limits, or a human-readable error string. */
fun checkInitiativeSizeLimit(contentType: String?, sizeBytes: Long): String? {
    val limit = when {
        contentType == null -> return null
        contentType.startsWith("application/pdf") || contentType == "application/pdf" ->
            INITIATIVE_LIMIT_PDF_BYTES
        contentType.startsWith("image/") -> INITIATIVE_LIMIT_IMAGE_BYTES
        contentType.startsWith("video/") -> INITIATIVE_LIMIT_VIDEO_BYTES
        else -> return null // unknown types: let server decide
    }
    return if (sizeBytes > limit) {
        val limitMb = limit / (1024 * 1024)
        "Fayl hajmi chegaradan oshdi (maks $limitMb MB)"
    } else null
}
