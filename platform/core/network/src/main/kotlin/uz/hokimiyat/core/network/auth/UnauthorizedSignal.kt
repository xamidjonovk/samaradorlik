package uz.hokimiyat.core.network.auth

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.asSharedFlow

/**
 * Broadcast emitted by [TokenAuthenticator] when refresh fails — the caller
 * (auth feature) reacts by clearing tokens and routing back to the login
 * graph. SharedFlow + replay=0 so late subscribers don't get a stale signal
 * after a successful re-login.
 */
@Singleton
class UnauthorizedSignal @Inject constructor() {

    private val _events = MutableSharedFlow<Unit>(
        replay = 0,
        extraBufferCapacity = 1,
        onBufferOverflow = BufferOverflow.DROP_OLDEST,
    )
    val events: SharedFlow<Unit> = _events.asSharedFlow()

    internal fun signal() {
        _events.tryEmit(Unit)
    }
}
