package uz.hokimiyat.feature.auth.ui.login

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.flow.collect
import uz.hokimiyat.core.network.api.AuthUser

/**
 * Stateful entry for the Login screen — owns the [LoginViewModel] and
 * forwards one-shot navigation events to the caller. Keep [LoginScreen]
 * stateless so previews and tests don't need Hilt.
 */
@Composable
fun LoginRoute(
    onAuthenticated: (AuthUser) -> Unit,
    onNeeds2faSetup: (bootstrapToken: String, expiresInSeconds: Long) -> Unit,
    onNeedsPasswordChange: (passwordChangeToken: String, expiresInSeconds: Long) -> Unit,
    viewModel: LoginViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(viewModel) {
        viewModel.events.collect { event ->
            when (event) {
                is LoginEvent.Authenticated -> onAuthenticated(event.user)
                is LoginEvent.Needs2faSetup -> onNeeds2faSetup(event.bootstrapToken, event.expiresInSeconds)
                is LoginEvent.NeedsPasswordChange ->
                    onNeedsPasswordChange(event.passwordChangeToken, event.expiresInSeconds)
            }
        }
    }

    LoginScreen(
        state = state,
        onUsernameChange = viewModel::onUsernameChange,
        onPasswordChange = viewModel::onPasswordChange,
        onTotpChange = viewModel::onTotpChange,
        onLocaleChange = viewModel::onLocaleChange,
        onSubmit = viewModel::login,
    )
}
