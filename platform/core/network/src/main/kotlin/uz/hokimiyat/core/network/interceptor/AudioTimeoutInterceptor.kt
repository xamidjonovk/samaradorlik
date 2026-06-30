package uz.hokimiyat.core.network.interceptor

import java.util.concurrent.TimeUnit
import okhttp3.Interceptor
import okhttp3.Response

/**
 * OkHttp interceptor that extends the read / call timeout for the virtual-
 * office audio-upload endpoint.
 *
 * Approach: path-based detection rather than a per-request tag.  Retrofit
 * does not expose a public API to attach OkHttp tags before the request is
 * built, so we key on the path suffix instead.  The path
 * `virtual-office/sessions/audio` is unique in this codebase and is safe to
 * match on.
 *
 * Why a path-check interceptor rather than a separate OkHttpClient:
 *  - Adds ~0 surface area to the DI graph (no extra @Provides, no qualifier).
 *  - Reuses all shared state: auth interceptor, authenticator, logging,
 *    HTTP/S redirect fix, connection pool.
 *  - OkHttp supports per-call timeout overrides via
 *    [Interceptor.Chain.withReadTimeout] / [withCallTimeout] — this is the
 *    canonical "single-client, per-call timeout" pattern documented in the
 *    OkHttp wiki.
 *
 * The audio endpoint runs Gemini STT + LLM task extraction inline and
 * frequently exceeds the global 30 s read timeout.  120 s gives the server a
 * generous window without touching the timeout on any other endpoint.
 *
 * Global 30 s timeouts are intentionally NOT changed — they protect all other
 * calls from hanging on slow servers.
 */
object AudioTimeoutInterceptor : Interceptor {

    /** URL path segment that identifies the audio-upload endpoint. */
    private const val AUDIO_PATH_SUFFIX = "virtual-office/sessions/audio"

    /** Extended timeout for the audio STT + LLM pipeline (seconds). */
    // OkHttp's Interceptor.Chain.withReadTimeout takes Int, not Long.
    private const val AUDIO_TIMEOUT_SECONDS: Int = 120

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        // BUG-8 fix: use contains rather than endsWith so a future versioned path
        // (e.g. /api/v2/virtual-office/sessions/audio) still picks up the 120 s
        // timeout without touching this file.
        if (!request.url.encodedPath.contains(AUDIO_PATH_SUFFIX)) {
            // Not the audio endpoint — proceed with global timeouts unchanged.
            return chain.proceed(request)
        }
        // Bump read timeout for this single call.
        // withCallTimeout is not available on Interceptor.Chain in older OkHttp
        // versions bundled with this project — read timeout is sufficient here
        // since we only need to wait longer for the server response body.
        // writeTimeout is left at the global value: audio bytes stream out
        // quickly; the server-side delay is in STT + LLM processing.
        return chain
            .withReadTimeout(AUDIO_TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .proceed(request)
    }
}
