package uz.hokimiyat.feature.auth.ui.biometric

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.flow.updateAndGet
import kotlinx.coroutines.launch
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import uz.hokimiyat.core.datastore.tokens.TokenStore

/** Idle threshold before a backgrounded session is re-locked. */
const val BIOMETRIC_LOCK_THRESHOLD_MS: Long = 30_000L

/** Hard cap on consecutive unlock failures before the session is logged out. */
const val BIOMETRIC_MAX_UNLOCK_FAILS: Int = 3

data class BiometricGateState(
    val shouldGate: Boolean = false,
    val locked: Boolean = false,
    val fails: Int = 0,
)

sealed interface BiometricGateEvent {
    /** Tokens were cleared after [BIOMETRIC_MAX_UNLOCK_FAILS] failed unlocks. */
    data object LoggedOut : BiometricGateEvent
}

@HiltViewModel
class BiometricGateViewModel @Inject constructor(
    appPreferences: AppPreferences,
    tokenStore: TokenStore,
    private val authRepository: AuthRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(BiometricGateState())
    val state: StateFlow<BiometricGateState> = _state.asStateFlow()

    private val _events = Channel<BiometricGateEvent>(Channel.BUFFERED)
    val events = _events.receiveAsFlow()

    private var backgroundedAt: Long? = null

    init {
        // Gate is active only when the user opted in *and* there's a session.
        // When either flips off (sign-out, toggle off in settings) we drop
        // residual lock + fail-counter so the gate doesn't strand a fresh
        // login behind a stale lock.
        viewModelScope.launch {
            combine(
                appPreferences.biometricEnabled,
                tokenStore.userIdFlow,
            ) { enabled, userId -> enabled && !userId.isNullOrBlank() }
                .collect { shouldGate ->
                    _state.update { current ->
                        if (shouldGate) current.copy(shouldGate = true)
                        else current.copy(shouldGate = false, locked = false, fails = 0)
                    }
                }
        }
    }

    fun onBackgrounded(nowMs: Long) {
        backgroundedAt = nowMs
    }

    fun onForegrounded(nowMs: Long) {
        val bgAt = backgroundedAt
        backgroundedAt = null
        if (bgAt != null &&
            nowMs - bgAt >= BIOMETRIC_LOCK_THRESHOLD_MS &&
            _state.value.shouldGate
        ) {
            _state.update { it.copy(locked = true) }
        }
    }

    fun onUnlockSuccess() {
        _state.update { it.copy(locked = false, fails = 0) }
    }

    fun onUnlockFail() {
        val updated = _state.updateAndGet { it.copy(fails = it.fails + 1) }
        if (updated.fails >= BIOMETRIC_MAX_UNLOCK_FAILS) {
            viewModelScope.launch {
                authRepository.logout()
                _state.update { it.copy(locked = false, fails = 0, shouldGate = false) }
                _events.send(BiometricGateEvent.LoggedOut)
            }
        }
    }
}
