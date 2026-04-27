package uz.hokimiyat.core.ui.error

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.ui.state.ErrorState

/**
 * Compose has no React-style render-time error boundary — exceptions thrown
 * during composition crash the host. Instead, ViewModels emit terminal
 * failures through [errorEvents] and this composable latches the most recent
 * one into [ErrorState] until the user taps retry.
 *
 * Render-time crashes still bubble to the activity-level handler installed by
 * the Sentry wiring under projects-yjc.15 — that's the catch-all.
 */
@Composable
fun ScreenErrorBoundary(
    errorEvents: Flow<AppError>,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier,
    onBack: (() -> Unit)? = null,
    title: String = "Kutilmagan xatolik", // common.unexpectedError
    hint: String = "Iltimos, qaytadan urinib ko'ring", // common.errorScreenHint
    content: @Composable () -> Unit,
) {
    var current by remember { mutableStateOf<AppError?>(null) }

    LaunchedEffect(errorEvents) {
        errorEvents.collect { current = it }
    }

    val latched = current
    if (latched != null) {
        ErrorState(
            modifier = modifier,
            title = title,
            message = hint,
            detail = latched.userMessage(),
            onRetry = {
                current = null
                onRetry()
            },
            onBack = onBack,
        )
    } else {
        content()
    }
}
