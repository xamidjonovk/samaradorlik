package uz.hokimiyat.core.network.auth

/**
 * Endpoints excluded from auth header injection + 401 refresh handling.
 * Mirrors AUTH_ENDPOINTS in shared/src/api/index.ts so behavior matches mobile.
 */
internal val AUTH_PATH_FRAGMENTS: List<String> = listOf(
    "/auth/login",
    "/auth/refresh",
    "/auth/2fa/setup",
    "/auth/2fa/verify",
)

internal fun String.isAuthEndpoint(): Boolean =
    AUTH_PATH_FRAGMENTS.any { contains(it) }
