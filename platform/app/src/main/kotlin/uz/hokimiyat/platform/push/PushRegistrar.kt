package uz.hokimiyat.platform.push

import com.google.firebase.messaging.FirebaseMessaging
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.suspendCancellableCoroutine
import retrofit2.HttpException
import timber.log.Timber
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import uz.hokimiyat.core.network.api.DeviceApi
import uz.hokimiyat.core.network.api.DeviceHeartbeatRequest
import uz.hokimiyat.core.network.api.DeviceRegisterRequest
import uz.hokimiyat.platform.BuildConfig

/**
 * Persists the FCM device token in the backend so the server can deliver push
 * to this install. Mirrors mobile/src/lib/push.ts `registerTokenWithBackend`:
 *
 *  - reuse cached `device_id` + token via heartbeat
 *  - re-register on token mismatch / heartbeat 404 (revoked or new token)
 *  - clear local cache + revoke server-side on sign-out
 *
 * Race-free: every entry point is suspending and reads the latest token via
 * [FirebaseMessaging.getToken]. Caller (PushSessionController, FcmTokenSink,
 * sign-out) decides when to invoke.
 */
@Singleton
class PushRegistrar @Inject constructor(
    private val deviceApi: DeviceApi,
    private val prefs: AppPreferences,
    private val firebaseMessaging: FirebaseMessaging,
) {

    /**
     * Refresh the backend's record of (this install ↔ current FCM token).
     * Called on auth-resume, login, and FCM `onNewToken`. Failures are logged
     * and swallowed — the WS/auth path must keep working even if push is down.
     */
    suspend fun ensureRegistered() {
        val token = runCatching { fetchToken() }
            .getOrElse {
                Timber.tag(TAG).w(it, "fetchToken failed")
                return
            }
        if (token.isNullOrBlank()) {
            Timber.tag(TAG).w("FCM token is null/blank — google-services config or Play Services missing")
            return
        }
        Timber.tag(TAG).i("FCM token resolved (len=%d) — syncing with backend", token.length)
        registerOrHeartbeat(token)
    }

    /**
     * Variant for the FCM token-refresh callback — token already known,
     * skip the [FirebaseMessaging.getToken] round-trip.
     */
    suspend fun onTokenRefreshed(token: String) {
        registerOrHeartbeat(token)
    }

    /** Best-effort revoke on sign-out. Never throws. */
    suspend fun unregister() {
        val deviceId = prefs.deviceId.first()
        if (!deviceId.isNullOrBlank()) {
            runCatching { deviceApi.unregister(deviceId) }
                .onFailure { Timber.tag(TAG).w(it, "unregister failed") }
        }
        runCatching { prefs.clearDeviceRegistration() }
        runCatching { firebaseMessaging.deleteToken().awaitUnit() }
            .onFailure { Timber.tag(TAG).w(it, "deleteToken failed") }
    }

    private suspend fun registerOrHeartbeat(token: String) {
        val cachedId = prefs.deviceId.first()
        val cachedToken = prefs.fcmToken.first()

        if (!cachedId.isNullOrBlank() && cachedToken == token) {
            val ok = runCatching {
                deviceApi.heartbeat(cachedId, DeviceHeartbeatRequest(appVersion = appVersion()))
            }
            if (ok.isSuccess) return
            // Heartbeat 404 ⇒ revoked / wiped server-side. Fall through to
            // re-register so the row is recreated with the same token.
            val cause = ok.exceptionOrNull()
            if (cause is CancellationException) throw cause
            if (cause !is HttpException || cause.code() != 404) {
                Timber.tag(TAG).w(cause, "heartbeat failed; re-registering")
            }
        }

        runCatching {
            val dto = deviceApi.register(
                DeviceRegisterRequest(
                    platform = "android",
                    fcmToken = token,
                    appVersion = appVersion(),
                ),
            )
            prefs.setDeviceRegistration(dto.id, token)
            Timber.tag(TAG).i("device registered id=%s user=%s", dto.id, dto.userId)
        }.onFailure {
            if (it is CancellationException) throw it
            Timber.tag(TAG).w(it, "register failed — push will not deliver until next sync")
        }
    }

    private suspend fun fetchToken(): String? =
        firebaseMessaging.token.await()?.takeIf { it.isNotBlank() }

    private fun appVersion(): String = BuildConfig.VERSION_NAME

    private companion object {
        const val TAG = "PushRegistrar"
    }
}

private suspend fun <T> com.google.android.gms.tasks.Task<T>.await(): T? =
    suspendCancellableCoroutine { cont ->
        addOnCompleteListener { task ->
            if (task.isCanceled) {
                cont.cancel()
            } else if (task.isSuccessful) {
                cont.resume(task.result)
            } else {
                cont.resumeWithException(task.exception ?: RuntimeException("Task failed"))
            }
        }
    }

private suspend fun com.google.android.gms.tasks.Task<Void>.awaitUnit() {
    suspendCancellableCoroutine<Unit> { cont ->
        addOnCompleteListener { task ->
            if (task.isCanceled) {
                cont.cancel()
            } else if (task.isSuccessful) {
                cont.resume(Unit)
            } else {
                cont.resumeWithException(task.exception ?: RuntimeException("Task failed"))
            }
        }
    }
}
