package uz.hokimiyat.core.ui.error

import uz.hokimiyat.core.common.error.AppError

/**
 * Pull a user-readable message from [AppError]. Mirrors the JS
 * `extractErrorMessage` helper in mobile/src/components/ScreenStatus.tsx —
 * prefer server-supplied detail, then local message, else null so the
 * caller can fall back to a localized default.
 */
fun AppError.userMessage(): String? = when (this) {
    is AppError.Http -> detail?.takeIf { it.isNotBlank() } ?: message
    else -> message?.takeIf { it.isNotBlank() }
}

/**
 * Stable key for i18n lookup. UI screens map this to a localized title via
 * `core:i18n` once the catalog is ported under projects-yjc.13.1.
 */
fun AppError.i18nKey(): String = when (this) {
    is AppError.Network -> "error.network"
    is AppError.Timeout -> "error.timeout"
    is AppError.Unauthorized -> "error.unauthorized"
    is AppError.Forbidden -> "error.forbidden"
    is AppError.NotFound -> "error.notFound"
    is AppError.Conflict -> "error.conflict"
    is AppError.Http -> "error.http.$status"
    is AppError.Serialization -> "error.serialization"
    is AppError.Unknown -> "error.unknown"
}
