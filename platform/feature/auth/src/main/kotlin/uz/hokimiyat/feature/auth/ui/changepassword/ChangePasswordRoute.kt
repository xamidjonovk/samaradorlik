package uz.hokimiyat.feature.auth.ui.changepassword

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.flow.collect
import uz.hokimiyat.core.network.api.AuthUser

/**
 * Stateful entry for the change-password screen — owns the
 * [ChangePasswordViewModel] and forwards one-shot navigation events. The
 * password-change token is read from `SavedStateHandle["passwordChangeToken"]`
 * populated by Navigation-Compose from `Route.ChangePassword(...)`.
 */
@Composable
fun ChangePasswordRoute(
    onAuthenticated: (AuthUser) -> Unit,
    onBackToLogin: () -> Unit,
    viewModel: ChangePasswordViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(viewModel) {
        viewModel.events.collect { event ->
            when (event) {
                is ChangePasswordEvent.Authenticated -> onAuthenticated(event.user)
                ChangePasswordEvent.BackToLogin -> onBackToLogin()
            }
        }
    }

    ChangePasswordScreen(
        state = state,
        onNewPasswordChange = viewModel::onNewPasswordChange,
        onConfirmChange = viewModel::onConfirmChange,
        onCancel = viewModel::cancel,
        onSubmit = viewModel::submit,
    )
}
