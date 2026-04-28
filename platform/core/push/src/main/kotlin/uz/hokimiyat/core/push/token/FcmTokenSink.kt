package uz.hokimiyat.core.push.token

/**
 * Hook for the device-registration flow that lives in feature:auth (or whoever
 * owns devicesApi.register/heartbeat). The default no-op binding lets core:push
 * stay self-contained — features that need it override the binding.
 */
fun interface FcmTokenSink {
    suspend fun onToken(token: String)
}
