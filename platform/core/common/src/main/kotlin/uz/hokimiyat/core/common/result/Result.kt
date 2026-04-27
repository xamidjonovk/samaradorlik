package uz.hokimiyat.core.common.result

import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onStart
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.error.toAppError

/**
 * Outcome wrapper for repository/UseCase calls.
 *
 * Loading is intentionally absent — UI-side loading state belongs to ViewModel
 * UiState; the data layer only emits terminal Success/Failure.
 */
sealed interface Result<out T> {
    data class Success<T>(val data: T) : Result<T>
    data class Failure(val error: AppError) : Result<Nothing>
}

inline fun <T, R> Result<T>.map(transform: (T) -> R): Result<R> = when (this) {
    is Result.Success -> Result.Success(transform(data))
    is Result.Failure -> this
}

inline fun <T> Result<T>.onSuccess(block: (T) -> Unit): Result<T> {
    if (this is Result.Success) block(data)
    return this
}

inline fun <T> Result<T>.onFailure(block: (AppError) -> Unit): Result<T> {
    if (this is Result.Failure) block(error)
    return this
}

fun <T> Result<T>.getOrNull(): T? = (this as? Result.Success)?.data

fun <T> Result<T>.errorOrNull(): AppError? = (this as? Result.Failure)?.error

/**
 * Wrap a suspend block. Any throwable is mapped to [AppError] — callers never
 * catch raw exceptions.
 */
suspend inline fun <T> resultOf(crossinline block: suspend () -> T): Result<T> =
    try {
        Result.Success(block())
    } catch (t: Throwable) {
        if (t is kotlinx.coroutines.CancellationException) throw t
        Result.Failure(t.toAppError())
    }

/**
 * Wrap a Flow so emissions are Result-shaped — terminal failures become
 * Result.Failure rather than collector-side throws.
 */
fun <T> Flow<T>.asResult(): Flow<Result<T>> = this
    .map<T, Result<T>> { Result.Success(it) }
    .catch { t ->
        if (t is kotlinx.coroutines.CancellationException) throw t
        emit(Result.Failure(t.toAppError()))
    }
    .onStart { /* no Loading emission — see kdoc above */ }
