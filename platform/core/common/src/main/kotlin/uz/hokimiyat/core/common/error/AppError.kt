package uz.hokimiyat.core.common.error

/**
 * Domain-level error model. Every throwable crossing the repository boundary
 * is mapped to one of these via [toAppError].
 *
 * UI consumes [AppError] directly — message keys live in core:i18n so each
 * variant maps to a localized string at presentation time.
 */
sealed class AppError(
    open val cause: Throwable? = null,
    open val message: String? = null,
) {

    /** No connectivity or socket failure before the request hit the server. */
    data class Network(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)

    /** Request reached the server and timed out before a response. */
    data class Timeout(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)

    /** Non-2xx response with HTTP semantics preserved for refresh/permission flows. */
    data class Http(
        val status: Int,
        val detail: String? = null,
        override val cause: Throwable? = null,
    ) : AppError(cause, detail)

    /** 401 specifically — separated so auth interceptor can short-circuit. */
    data class Unauthorized(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)

    /** 403 — token is valid but the role lacks the permission. */
    data class Forbidden(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)

    /** 404 — resource not found. */
    data class NotFound(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)

    /** 409 — write conflicts (saved-view name collision, status transitions). */
    data class Conflict(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)

    /** Server-side parse / decode failure, or unexpected response shape. */
    data class Serialization(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)

    /** Catch-all for any error not classified above. */
    data class Unknown(
        override val cause: Throwable? = null,
        override val message: String? = null,
    ) : AppError(cause, message)
}
