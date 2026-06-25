package uz.hokimiyat.feature.auth.ui.login

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.LoginOutcome
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import uz.hokimiyat.core.i18n.LocaleManager
import uz.hokimiyat.core.i18n.SupportedLocales
import uz.hokimiyat.feature.auth.domain.LoginUseCase

@HiltViewModel
class LoginViewModel @Inject constructor(
    private val loginUseCase: LoginUseCase,
    private val localeManager: LocaleManager,
    private val preferences: AppPreferences,
) : ViewModel() {

    private val _state = MutableStateFlow(LoginUiState())
    val state: StateFlow<LoginUiState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            val stored = preferences.localeOverride.first()
            val resolved = stored?.takeIf(SupportedLocales::isSupported)
                ?: SupportedLocales.DEFAULT_TAG
            _state.update { it.copy(activeLocaleTag = resolved) }
        }
    }

    // Navigation events are one-shot: consumed by the route, not state-restored.
    // Channel.BUFFERED so a fast double-tap doesn't drop the success event.
    private val _events = Channel<LoginEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    fun onUsernameChange(value: String) = _state.update {
        it.copy(
            username = value.trim().lowercase(),
            usernameError = null,
            serverError = null,
        )
    }

    fun onPasswordChange(value: String) = _state.update {
        it.copy(password = value, passwordError = null, serverError = null)
    }

    fun onTotpChange(value: String) {
        val digits = value.filter(Char::isDigit).take(LoginUiState.TOTP_LENGTH)
        _state.update { it.copy(totpCode = digits, totpError = null, serverError = null) }
    }

    fun onLocaleChange(tag: String) {
        if (!SupportedLocales.isSupported(tag) || tag == _state.value.activeLocaleTag) return
        _state.update { it.copy(activeLocaleTag = tag) }
        viewModelScope.launch { localeManager.setOverride(tag) }
    }

    fun login() {
        val current = _state.value
        if (current.isSubmitting) return

        val usernameError = validateUsername(current.username)
        val passwordError = if (current.password.isBlank()) FieldError.PasswordRequired else null
        val totpError = when {
            !current.needsTotp -> null
            current.totpCode.isBlank() -> FieldError.TotpRequired
            current.totpCode.length != LoginUiState.TOTP_LENGTH -> FieldError.TotpFormat
            else -> null
        }
        if (usernameError != null || passwordError != null || totpError != null) {
            _state.update {
                it.copy(
                    usernameError = usernameError,
                    passwordError = passwordError,
                    totpError = totpError,
                )
            }
            return
        }

        _state.update { it.copy(isSubmitting = true, serverError = null) }

        viewModelScope.launch {
            val totp = current.totpCode.takeIf { it.isNotBlank() }
            when (val result = loginUseCase(current.username, current.password, totp)) {
                is Result.Success -> handleSuccess(result.data)
                is Result.Failure -> handleFailure(result.error)
            }
        }
    }

    private suspend fun handleSuccess(outcome: LoginOutcome) {
        _state.update { it.copy(isSubmitting = false) }
        when (outcome) {
            is LoginOutcome.Authenticated -> _events.send(LoginEvent.Authenticated(outcome.user))
            is LoginOutcome.Needs2faSetup -> _events.send(
                LoginEvent.Needs2faSetup(outcome.bootstrapToken, outcome.expiresInSeconds),
            )
            is LoginOutcome.NeedsPasswordChange -> _events.send(
                LoginEvent.NeedsPasswordChange(
                    outcome.passwordChangeToken,
                    outcome.expiresInSeconds,
                ),
            )
        }
    }

    private fun handleFailure(error: AppError) {
        // Mirror frontend (auth)/login/page.tsx: a 401 with "2FA" detail means
        // password was correct but the user must supply a TOTP — flip into the
        // 2FA-prompt mode instead of showing the invalid-credentials banner.
        // ErrorMapper routes 401 to AppError.Unauthorized (carrying the detail
        // as `message`), so check that variant first; the AppError.Http branch
        // covers any non-canonical 401 path that bypassed the mapper.
        val detail = when (error) {
            is AppError.Unauthorized -> error.message
            is AppError.Http -> if (error.status == 401) error.detail else null
            else -> null
        }.orEmpty()
        val needs2fa = detail.contains("2FA", ignoreCase = true)
        val wasOnTotpStep = _state.value.needsTotp

        val server = when {
            needs2fa -> null
            error is AppError.Http && error.status == 429 -> ServerError.RateLimited
            error is AppError.Unauthorized || (error is AppError.Http && error.status == 401) ->
                ServerError.InvalidCredentials
            else -> ServerError.Generic
        }

        // Field-level feedback for the TOTP retry path: if the TOTP form was
        // already showing and the server rejected the code with another 2FA
        // 401, surface a wrong-code error inline so the user knows the submit
        // happened. The first-time 2FA detection (form just opened) stays
        // silent — there's nothing wrong yet.
        val totpFieldError = if (needs2fa && wasOnTotpStep) FieldError.TotpInvalid else null

        _state.update {
            it.copy(
                isSubmitting = false,
                needsTotp = it.needsTotp || needs2fa,
                totpError = totpFieldError ?: it.totpError,
                serverError = server,
            )
        }
    }

    private fun validateUsername(value: String): FieldError? = when {
        value.isBlank() -> FieldError.UsernameRequired
        !USERNAME_REGEX.matches(value) -> FieldError.UsernameInvalid
        else -> null
    }

    private companion object {
        // Lowercase ASCII letters/digits/_./-, 3..64 chars. Server is the
        // source of truth — this just catches obvious typos before a round-trip.
        val USERNAME_REGEX = Regex("^[a-z0-9._-]{3,64}$")
    }
}
