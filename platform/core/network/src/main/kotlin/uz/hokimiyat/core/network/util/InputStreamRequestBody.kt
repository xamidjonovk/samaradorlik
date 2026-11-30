package uz.hokimiyat.core.network.util

import java.io.InputStream
import okhttp3.MediaType
import okhttp3.RequestBody
import okio.BufferedSink

/**
 * A streaming [RequestBody] that pumps bytes from [streamProvider] into OkHttp's
 * [BufferedSink] in [CHUNK_SIZE]-byte chunks. Heap usage is bounded to one chunk
 * regardless of file size — safe for 500 MB video uploads on low-memory devices.
 *
 * Usage:
 * ```
 * InputStreamRequestBody(mediaType, contentLength) { resolver.openInputStream(uri)!! }
 * ```
 *
 * [streamProvider] is called fresh on every [writeTo] invocation so OkHttp can
 * retry the request on auth token refresh (the stream must be re-openable; any
 * single-read stream must be wrapped in a factory that re-opens it).
 *
 * @param mediaType      MIME type forwarded in `Content-Type`.
 * @param contentLength  Byte count reported to the server for `Content-Length`.
 *                       Pass -1 if unknown (chunked transfer encoding will be used).
 * @param streamProvider Factory that returns a fresh [InputStream] on each call.
 */
class InputStreamRequestBody(
    private val mediaType: MediaType?,
    private val contentLength: Long,
    private val streamProvider: () -> InputStream,
) : RequestBody() {

    override fun contentType(): MediaType? = mediaType

    override fun contentLength(): Long = contentLength

    override fun writeTo(sink: BufferedSink) {
        val buffer = ByteArray(CHUNK_SIZE)
        streamProvider().use { stream ->
            var read: Int
            while (stream.read(buffer).also { read = it } != -1) {
                sink.write(buffer, 0, read)
            }
        }
    }

    private companion object {
        const val CHUNK_SIZE = 64 * 1024 // 64 KB
    }
}
