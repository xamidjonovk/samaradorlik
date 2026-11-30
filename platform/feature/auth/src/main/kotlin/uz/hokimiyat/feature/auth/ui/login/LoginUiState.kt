package uz.hokimiyat.feature.auth.ui.login

import uz.hokimiyat.core.network.api.AuthUser

/**
 * Form + screen state for the Login screen. Mirrors the
 * `mobile/app/login.tsx` Hook Form scope: username/password/totp values,
 * field-level errors, server-error banner, and the 2FA-prompt toggle that
 * appears after the first 401 from the API.
 */
data class LoginUiState(
    val username: String = "",
    val password: String = "",
    val totpCode: String = "",
    val needsTotp: Boolean = false,
    val usernameError: FieldError? = null,
    val passwordError: FieldError? = null,
    val totpError: FieldError? = null,
    val serverError: ServerError? = null,
    val isSubmitting: Boolean = false,
    val activeLocaleTag: String = "uz",
) {
    val canSubmit: Boolean
        get() = !isSubmitting && username.isNotBlank() && password.isNotBlank() &&
            (!needsTotp || totpCode.length == TOTP_LENGTH)

    companion object {
        const val TOTP_LENGTH = 6
    }
}

/** Field-level validation error keys. UI maps to localized strings. */
enum class FieldError {
    UsernameRequired,
    UsernameInvalid,
    PasswordRequired,
    TotpRequired,
    TotpFormat,

    /** Backend rejected a submitted TOTP — wrong/expired code. */
    TotpInvalid,
}

/** Server-error banner keys. UI maps to localized strings. */
enum class ServerError {
    InvalidCredentials,
    RateLimited,
    Generic,
}

/**
 * One-shot navigation events. Surfaced as a Channel/Flow from the ViewModel
 * so successful auth advances the user even if the screen recomposes.
 */
sealed interface LoginEvent {
    data class Authenticated(val user: AuthUser) : LoginEvent
    data class Needs2faSetup(val bootstrapToken: String, val expiresInSeconds: Long) : LoginEvent
    data class NeedsPasswordChange(
        val passwordChangeToken: String,
        val expiresInSeconds: Long,
    ) : LoginEvent
}
