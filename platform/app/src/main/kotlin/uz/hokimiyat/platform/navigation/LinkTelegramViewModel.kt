package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.TelegramRepository

/**
 * Telegram account linking screen state (samaradorlik-47k.5 / TG-5).
 *
 * Mirrors the web panel: phone → init → deeplink (opened via Intent) → poll
 * status until linked. Polling is a [viewModelScope] job, so it is cancelled
 * automatically when the screen leaves composition.
 */
data class LinkTelegramUiState(
    val loading: Boolean = true,
    val submitting: Boolean = false,
    /** Digits only, max 9 — the +998 prefix is presentation, not state. */
    val phoneDigits: String = "",
    val deeplink: String? = null,
    val status: String? = null,
    val linked: Boolean = false,
    val linkedPhone: String? = null,
    val error: String? = null,
) {
    val phoneComplete: Boolean get() = phoneDigits.length == PHONE_DIGITS

    companion object {
        const val PHONE_DIGITS = 9
    }
}

@HiltViewModel
class LinkTelegramViewModel @Inject constructor(
    private val telegramRepository: TelegramRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(LinkTelegramUiState())
    val state: StateFlow<LinkTelegramUiState> = _state.asStateFlow()

    private var pollJob: Job? = null

    init {
        refreshStatus()
    }

    private fun refreshStatus() {
        viewModelScope.launch {
            // A failed first read is non-fatal — the phone form still works, so
            // either way we just drop the loading flag afterwards.
            val res = telegramRepository.status()
            if (res is Result.Success) {
                applyStatus(
                    status = res.data.status,
                    linked = res.data.linked,
                    phone = res.data.phone,
                )
            }
            _state.update { it.copy(loading = false) }
        }
    }

    private fun applyStatus(status: String?, linked: Boolean, phone: String?) {
        if (linked) {
            stopPolling()
            _state.update {
                it.copy(status = STATUS_LINKED, linked = true, linkedPhone = phone)
            }
            return
        }
        if (status == STATUS_EXPIRED) {
            // Token is dead — drop the deeplink so the user reissues.
            stopPolling()
            _state.update { it.copy(status = status, deeplink = null) }
            return
        }
        _state.update { it.copy(status = status) }
    }

    /** Keeps only digits, drops a leading 998 country code, caps at 9. */
    fun onPhoneChange(raw: String) {
        var digits = raw.filter { it.isDigit() }
        if (digits.startsWith(COUNTRY_CODE)) digits = digits.drop(COUNTRY_CODE.length)
        _state.update {
            it.copy(
                phoneDigits = digits.take(LinkTelegramUiState.PHONE_DIGITS),
                error = null,
            )
        }
    }

    fun submit() {
        val current = _state.value
        if (!current.phoneComplete || current.submitting) return

        _state.update { it.copy(submitting = true, error = null) }
        viewModelScope.launch {
            when (val res = telegramRepository.init("+$COUNTRY_CODE${current.phoneDigits}")) {
                is Result.Success -> {
                    _state.update {
                        it.copy(
                            submitting = false,
                            deeplink = res.data.deeplink,
                            status = STATUS_PENDING,
                        )
                    }
                    startPolling()
                }
                is Result.Failure -> _state.update {
                    it.copy(submitting = false, error = res.error.message)
                }
            }
        }
    }

    /** Back to the phone form — e.g. the user mistyped the number. */
    fun reset() {
        stopPolling()
        _state.update { it.copy(deeplink = null, status = null, error = null) }
    }

    fun relink() {
        stopPolling()
        _state.update {
            it.copy(linked = false, linkedPhone = null, deeplink = null, status = null)
        }
    }

    private fun startPolling() {
        stopPolling()
        pollJob = viewModelScope.launch {
            while (isActive) {
                delay(POLL_INTERVAL_MS)
                when (val res = telegramRepository.status()) {
                    is Result.Success -> {
                        applyStatus(res.data.status, res.data.linked, res.data.phone)
                        if (_state.value.linked || _state.value.status == STATUS_EXPIRED) return@launch
                    }
                    // Transient failure — keep polling.
                    is Result.Failure -> Unit
                }
            }
        }
    }

    private fun stopPolling() {
        pollJob?.cancel()
        pollJob = null
    }

    override fun onCleared() {
        stopPolling()
        super.onCleared()
    }

    private companion object {
        const val POLL_INTERVAL_MS = 3_000L
        const val COUNTRY_CODE = "998"
        const val STATUS_PENDING = "pending"
        const val STATUS_LINKED = "linked"
        const val STATUS_EXPIRED = "expired"
    }
}

/** Formats 9 subscriber digits as `+998 90 123 45 67` for display. */
fun formatUzPhone(digits: String): String {
    val parts = listOfNotNull(
        digits.take(2).takeIf { it.isNotEmpty() },
        digits.drop(2).take(3).takeIf { it.isNotEmpty() },
        digits.drop(5).take(2).takeIf { it.isNotEmpty() },
        digits.drop(7).take(2).takeIf { it.isNotEmpty() },
    )
    return if (parts.isEmpty()) "+998 " else "+998 ${parts.joinToString(" ")}"
}
