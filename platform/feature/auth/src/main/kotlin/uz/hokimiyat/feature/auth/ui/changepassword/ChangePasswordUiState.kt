package uz.hokimiyat.feature.auth.ui.changepassword

import uz.hokimiyat.core.network.api.AuthUser

/**
 * Form + screen state for the change-password screen. Mirrors the
 * frontend `app/(auth)/change-password/page.tsx`: new password + confirm
 * fields, server-error banner, submit-in-flight flag.
 */
data class ChangePasswordUiState(
    val newPassword: String = "",
    val confirmPassword: String = "",
    val newPasswordError: PasswordFieldError? = null,
    val confirmError: PasswordFieldError? = null,
    val serverError: ChangePasswordServerError? = null,
    val isSubmitting: Boolean = false,
) {
    val canSubmit: Boolean
        get() = !isSubmitting &&
            newPassword.length >= MIN_LENGTH &&
            newPassword == confirmPassword

    companion object {
        const val MIN_LENGTH = 8
        const val MAX_LENGTH = 128
    }
}

enum class PasswordFieldError {
    TooShort,
    Mismatch,
}

enum class ChangePasswordServerError {
    /** 400 with "differ" detail — must differ from temp password. */
    SameAsTemp,
    /** 400 generic — does not meet requirements (length 8..128). */
    Invalid,
    /** 401 — token expired/rejected; UI should bounce back to login. */
    SessionExpired,
    Generic,
}

sealed interface ChangePasswordEvent {
    data class Authenticated(val user: AuthUser) : ChangePasswordEvent
    /** User cancelled or token expired — return to Login. */
    data object BackToLogin : ChangePasswordEvent
}
