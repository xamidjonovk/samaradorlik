package uz.hokimiyat.feature.auth.ui.setup2fa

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
import uz.hokimiyat.feature.auth.domain.Setup2faUseCase

@HiltViewModel
class Setup2faViewModel @Inject constructor(
    private val useCase: Setup2faUseCase,
    savedStateHandle: SavedStateHandle,
) : ViewModel() {

    /** Bootstrap token from `Route.Setup2fa(bootstrapToken, ...)`. */
    private val bootstrapToken: String =
        requireNotNull(savedStateHandle[BOOTSTRAP_TOKEN_KEY]) {
            "Setup2faViewModel requires bootstrapToken nav arg"
        }

    private val _state = MutableStateFlow(Setup2faUiState())
    val state: StateFlow<Setup2faUiState> = _state.asStateFlow()

    private val _events = Channel<Setup2faEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    init {
        loadChallenge()
    }

    fun onCodeChange(value: String) {
        val digits = value.filter(Char::isDigit).take(Setup2faUiState.CODE_LENGTH)
        _state.update { it.copy(code = digits, verifyError = null) }
    }

    fun verify() {
        val current = _state.value
        if (!current.canVerify) return
        _state.update { it.copy(isVerifying = true, verifyError = null) }

        viewModelScope.launch {
            when (val result = useCase.verify(bootstrapToken, current.code)) {
                is Result.Success -> {
                    _state.update { it.copy(isVerifying = false) }
                    _events.send(Setup2faEvent.Authenticated(result.data))
                }
                is Result.Failure -> handleVerifyFailure(result.error)
            }
        }
    }

    fun cancel() {
        viewModelScope.launch { _events.send(Setup2faEvent.Cancelled) }
    }

    fun retryStart() {
        if (_state.value.status !is Setup2faStatus.SetupFailed) return
        _state.update { it.copy(status = Setup2faStatus.Loading) }
        loadChallenge()
    }

    private fun loadChallenge() {
        viewModelScope.launch {
            when (val result = useCase.start(bootstrapToken)) {
                is Result.Success -> _state.update {
                    it.copy(
                        status = Setup2faStatus.Ready(
                            qrUri = result.data.qrUri,
                            secret = result.data.secret,
                        ),
                    )
                }
                is Result.Failure -> handleStartFailure(result.error)
            }
        }
    }

    private suspend fun handleStartFailure(error: AppError) {
        // 401 on `start` means the bootstrap token is dead — bounce to Login
        // so the user gets fresh credentials. Any other failure surfaces the
        // setup-failed screen so the user can retry without re-logging in.
        if (error.isUnauthorized()) {
            _events.send(Setup2faEvent.BackToLogin)
            return
        }
        _state.update { it.copy(status = Setup2faStatus.SetupFailed) }
    }

    private suspend fun handleVerifyFailure(error: AppError) {
        // Mirror mobile/app/setup-2fa.tsx: 400 = wrong code (recoverable),
        // 401 = bootstrap token expired (terminal, kick back to login),
        // anything else = generic verify failure.
        when {
            error is AppError.Http && error.status == 400 ->
                _state.update { it.copy(isVerifying = false, verifyError = VerifyError.WrongCode) }
            error.isUnauthorized() -> {
                _state.update {
                    it.copy(isVerifying = false, verifyError = VerifyError.SessionExpired)
                }
                _events.send(Setup2faEvent.BackToLogin)
            }
            else -> _state.update {
                it.copy(isVerifying = false, verifyError = VerifyError.Generic)
            }
        }
    }

    private fun AppError.isUnauthorized(): Boolean =
        this is AppError.Unauthorized || (this is AppError.Http && status == 401)

    private companion object {
        const val BOOTSTRAP_TOKEN_KEY = "bootstrapToken"
    }
}
