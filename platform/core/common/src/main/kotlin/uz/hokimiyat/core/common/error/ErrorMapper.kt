package uz.hokimiyat.core.common.error

import java.io.IOException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import retrofit2.HttpException

/**
 * Map any throwable raised by the network/persistence stack to [AppError].
 *
 * Repository implementations call this at their boundary so call sites only
 * ever see Result<_, AppError> — no raw exceptions leak upward.
 */
fun Throwable.toAppError(): AppError = when (this) {
    is AppErrorException -> error

    is HttpException -> mapHttp(this)

    is SocketTimeoutException ->
        AppError.Timeout(cause = this, message = message)

    is UnknownHostException ->
        AppError.Network(cause = this, message = message)

    is IOException ->
        AppError.Network(cause = this, message = message)

    is SerializationException ->
        AppError.Serialization(cause = this, message = message)

    else ->
        AppError.Unknown(cause = this, message = message)
}

/**
 * Repository code can `throw AppErrorException(AppError.Conflict(...))` to surface
 * a domain-level error from a non-network code path (validation, cache miss, ...).
 */
class AppErrorException(val error: AppError) : RuntimeException(error.message)

private val errorJson = Json { ignoreUnknownKeys = true; isLenient = true }

private fun mapHttp(http: HttpException): AppError {
    val status = http.code()
    val detail = parseDetail(http)
    return when (status) {
        401 -> AppError.Unauthorized(cause = http, message = detail)
        403 -> AppError.Forbidden(cause = http, message = detail)
        404 -> AppError.NotFound(cause = http, message = detail)
        409 -> AppError.Conflict(cause = http, message = detail)
        in 400..499, in 500..599 -> AppError.Http(status = status, detail = detail, cause = http)
        else -> AppError.Unknown(cause = http, message = detail)
    }
}

/**
 * FastAPI returns `{"detail": "..."}` on errors. Pull it out so user-facing
 * messages can surface server context when present.
 */
private fun parseDetail(http: HttpException): String? = runCatching {
    val body = http.response()?.errorBody()?.string().orEmpty()
    if (body.isBlank()) return@runCatching null
    val element = errorJson.parseToJsonElement(body) as? JsonObject ?: return@runCatching null
    element["detail"]?.jsonPrimitive?.contentOrNull
}.getOrNull()
