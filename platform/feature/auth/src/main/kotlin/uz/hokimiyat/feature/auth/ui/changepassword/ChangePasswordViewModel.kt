package uz.hokimiyat.feature.auth.ui.changepassword

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.feature.auth.domain.ChangePasswordUseCase

@HiltViewModel
class ChangePasswordViewModel @Inject constructor(
    private val useCase: ChangePasswordUseCase,
    savedStateHandle: SavedStateHandle,
) : ViewModel() {

    /** Token from `Route.ChangePassword(passwordChangeToken, ...)`. */
    private val passwordChangeToken: String =
        requireNotNull(savedStateHandle[TOKEN_KEY]) {
            "ChangePasswordViewModel requires passwordChangeToken nav arg"
        }

    private val _state = MutableStateFlow(ChangePasswordUiState())
    val state: StateFlow<ChangePasswordUiState> = _state.asStateFlow()

    private val _events = Channel<ChangePasswordEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    fun onNewPasswordChange(value: String) = _state.update {
        it.copy(newPassword = value, newPasswordError = null, serverError = null)
    }

    fun onConfirmChange(value: String) = _state.update {
        it.copy(confirmPassword = value, confirmError = null, serverError = null)
    }

    fun cancel() {
        viewModelScope.launch { _events.send(ChangePasswordEvent.BackToLogin) }
    }

    fun submit() {
        val current = _state.value
        if (current.isSubmitting) return

        val newError = when {
            current.newPassword.length < ChangePasswordUiState.MIN_LENGTH ->
                PasswordFieldError.TooShort
            else -> null
        }
        val confirmError = if (current.newPassword != current.confirmPassword) {
            PasswordFieldError.Mismatch
        } else null

        if (newError != null || confirmError != null) {
            _state.update {
                it.copy(newPasswordError = newError, confirmError = confirmError)
            }
            return
        }

        _state.update { it.copy(isSubmitting = true, serverError = null) }

        viewModelScope.launch {
            when (val result = useCase(passwordChangeToken, current.newPassword)) {
                is Result.Success -> {
                    _state.update { it.copy(isSubmitting = false) }
                    _events.send(ChangePasswordEvent.Authenticated(result.data))
                }
                is Result.Failure -> handleFailure(result.error)
            }
        }
    }

    private suspend fun handleFailure(error: AppError) {
        // Mirror frontend change-password/page.tsx error mapping:
        //   400 + "differ"  → must differ from temp password
        //   400 generic     → invalid (length / charset)
        //   401             → token expired, kick back to login
        //   else            → generic
        val server = when {
            error is AppError.Http && error.status == 400 -> {
                if (error.detail.orEmpty().contains("differ", ignoreCase = true)) {
                    ChangePasswordServerError.SameAsTemp
                } else {
                    ChangePasswordServerError.Invalid
                }
            }
            error is AppError.Unauthorized || (error is AppError.Http && error.status == 401) ->
                ChangePasswordServerError.SessionExpired
            else -> ChangePasswordServerError.Generic
        }

        _state.update { it.copy(isSubmitting = false, serverError = server) }

        if (server == ChangePasswordServerError.SessionExpired) {
            _events.send(ChangePasswordEvent.BackToLogin)
        }
    }

    private companion object {
        const val TOKEN_KEY = "passwordChangeToken"
    }
}
