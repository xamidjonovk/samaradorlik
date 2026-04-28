package uz.hokimiyat.feature.auth.ui.biometric

import android.content.Context
import android.content.ContextWrapper
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import kotlinx.coroutines.suspendCancellableCoroutine

/**
 * Reports the host device's biometric posture. Mirrors the
 * `isBiometricAvailable()` check in `mobile/src/lib/biometric.ts`, but with
 * finer granularity so the UI can distinguish "no enrollment" (user can
 * fix in Settings) from "no hardware" (user can't).
 */
enum class BiometricAvailability {
    Available,
    NoHardware,
    NotEnrolled,
    Unavailable,
}

/**
 * Outcome of a single `authenticate()` call. `Failed` is reserved for
 * future callers — the current prompt configuration (BIOMETRIC_STRONG +
 * DEVICE_CREDENTIAL) handles transient mis-reads itself, so failed
 * fingerprint reads never resume the coroutine.
 */
sealed interface BiometricAuthResult {
    data object Success : BiometricAuthResult
    /** User pressed cancel/back, or the system cancelled the prompt. */
    data object UserCancel : BiometricAuthResult
    /** Hardware/lockout/no-enrollment error mid-prompt. */
    data class Error(val code: Int, val message: String) : BiometricAuthResult
    data object Failed : BiometricAuthResult
}

/** Strong biometric, with PIN/pattern fallback — matches mobile's `disableDeviceFallback: false`. */
private const val ALLOWED_AUTHENTICATORS =
    BiometricManager.Authenticators.BIOMETRIC_STRONG or
        BiometricManager.Authenticators.DEVICE_CREDENTIAL

fun biometricAvailability(context: Context): BiometricAvailability {
    val manager = BiometricManager.from(context)
    return when (manager.canAuthenticate(ALLOWED_AUTHENTICATORS)) {
        BiometricManager.BIOMETRIC_SUCCESS -> BiometricAvailability.Available
        BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE,
        BiometricManager.BIOMETRIC_ERROR_HW_UNAVAILABLE -> BiometricAvailability.NoHardware
        BiometricManager.BIOMETRIC_ERROR_NONE_ENROLLED -> BiometricAvailability.NotEnrolled
        else -> BiometricAvailability.Unavailable
    }
}

/**
 * Show the system biometric prompt and suspend until the user resolves it.
 * `BIOMETRIC_STRONG | DEVICE_CREDENTIAL` allows fall-through to PIN/pattern
 * which is incompatible with a custom negative button — the system supplies
 * its own cancel affordance instead.
 */
suspend fun authenticateBiometric(
    activity: FragmentActivity,
    title: String,
    subtitle: String? = null,
): BiometricAuthResult = suspendCancellableCoroutine { cont ->
    val executor = ContextCompat.getMainExecutor(activity)
    val callback = object : BiometricPrompt.AuthenticationCallback() {
        override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
            if (cont.isActive) cont.resumeWith(Result.success(BiometricAuthResult.Success))
        }

        override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
            if (!cont.isActive) return
            val mapped = when (errorCode) {
                BiometricPrompt.ERROR_USER_CANCELED,
                BiometricPrompt.ERROR_NEGATIVE_BUTTON,
                BiometricPrompt.ERROR_CANCELED -> BiometricAuthResult.UserCancel
                else -> BiometricAuthResult.Error(errorCode, errString.toString())
            }
            cont.resumeWith(Result.success(mapped))
        }

        // Intentionally ignored: a wrong fingerprint keeps the prompt open
        // for retry until the user gives up or a hard error fires.
        override fun onAuthenticationFailed() = Unit
    }

    val prompt = BiometricPrompt(activity, executor, callback)
    val info = BiometricPrompt.PromptInfo.Builder()
        .setTitle(title)
        .apply { subtitle?.let(::setSubtitle) }
        .setAllowedAuthenticators(ALLOWED_AUTHENTICATORS)
        .build()

    prompt.authenticate(info)
}

/** Walks ContextWrappers to the underlying [FragmentActivity], or null. */
internal tailrec fun Context.findFragmentActivity(): FragmentActivity? = when (this) {
    is FragmentActivity -> this
    is ContextWrapper -> baseContext.findFragmentActivity()
    else -> null
}
