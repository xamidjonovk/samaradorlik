package uz.hokimiyat.feature.auth.ui.setup2fa

import uz.hokimiyat.core.network.api.AuthUser

/**
 * Top-level status for the 2FA-setup flow. The screen renders a different
 * layout per state — full-screen spinner while `start` is in flight, full
 * "back to login" affordance on irrecoverable setup errors, and the QR +
 * verify form once the challenge is in hand.
 */
sealed interface Setup2faStatus {
    data object Loading : Setup2faStatus
    data class Ready(val qrUri: String, val secret: String) : Setup2faStatus
    /** `start()` failed terminally — UI shows the back-to-login fallback. */
    data object SetupFailed : Setup2faStatus
}

data class Setup2faUiState(
    val status: Setup2faStatus = Setup2faStatus.Loading,
    val code: String = "",
    val isVerifying: Boolean = false,
    val verifyError: VerifyError? = null,
) {
    val canVerify: Boolean
        get() = status is Setup2faStatus.Ready && !isVerifying && code.length == CODE_LENGTH

    companion object {
        const val CODE_LENGTH = 6
    }
}

/** Discrete verify-step errors. UI maps to localized strings. */
enum class VerifyError {
    WrongCode,
    SessionExpired,
    Generic,
}

/** One-shot navigation events. */
sealed interface Setup2faEvent {
    data class Authenticated(val user: AuthUser) : Setup2faEvent
    /** Bootstrap token has expired or was rejected — return to Login. */
    data object BackToLogin : Setup2faEvent
    /** User-initiated cancel. */
    data object Cancelled : Setup2faEvent
}
