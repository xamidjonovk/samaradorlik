package uz.hokimiyat.feature.auth.ui.setup2fa

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.flow.collect
import uz.hokimiyat.core.network.api.AuthUser

/**
 * Stateful entry for the 2FA setup screen — owns the [Setup2faViewModel]
 * and forwards one-shot navigation events. The bootstrap token is read by
 * the ViewModel from `SavedStateHandle["bootstrapToken"]`, populated by
 * Navigation-Compose from `Route.Setup2fa(bootstrapToken = ...)`.
 */
@Composable
fun Setup2faRoute(
    onAuthenticated: (AuthUser) -> Unit,
    onBackToLogin: () -> Unit,
    viewModel: Setup2faViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(viewModel) {
        viewModel.events.collect { event ->
            when (event) {
                is Setup2faEvent.Authenticated -> onAuthenticated(event.user)
                Setup2faEvent.BackToLogin,
                Setup2faEvent.Cancelled -> onBackToLogin()
            }
        }
    }

    Setup2faScreen(
        state = state,
        onCodeChange = viewModel::onCodeChange,
        onVerify = viewModel::verify,
        onCancel = viewModel::cancel,
        onRetryStart = viewModel::retryStart,
    )
}
