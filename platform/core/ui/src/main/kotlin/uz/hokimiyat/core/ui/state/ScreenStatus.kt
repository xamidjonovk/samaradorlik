package uz.hokimiyat.core.ui.state

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.ui.error.userMessage

/**
 * UiState union driven by ViewModel. Keeps screens declarative — render the
 * full state, no imperative `if (loading) ... else if (error) ...` ladders.
 */
sealed interface ScreenStatusState<out T> {
    data object Loading : ScreenStatusState<Nothing>
    data class Error(
        val error: AppError,
        val title: String? = null,
    ) : ScreenStatusState<Nothing>
    data class Content<T>(val data: T) : ScreenStatusState<T>
}

/**
 * Switching wrapper. Renders [LoadingState] / [ErrorState] / your content
 * lambda based on [state]. Pass `onRetry` to wire pull-to-refresh / button.
 */
@Composable
fun <T> ScreenStatus(
    state: ScreenStatusState<T>,
    modifier: Modifier = Modifier,
    onRetry: (() -> Unit)? = null,
    onBack: (() -> Unit)? = null,
    content: @Composable (T) -> Unit,
) {
    when (state) {
        is ScreenStatusState.Loading -> LoadingState(modifier = modifier)
        is ScreenStatusState.Error -> ErrorState(
            modifier = modifier,
            title = state.title ?: "Xatolik yuz berdi",
            message = state.error.userMessage(),
            onRetry = onRetry,
            onBack = onBack,
        )
        is ScreenStatusState.Content -> content(state.data)
    }
}
