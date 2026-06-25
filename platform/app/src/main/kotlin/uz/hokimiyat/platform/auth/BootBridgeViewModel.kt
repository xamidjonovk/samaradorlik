package uz.hokimiyat.platform.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.Json
import timber.log.Timber
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.AuthUser

sealed interface BootState {
    data object Loading : BootState
    data class Ready(val authenticated: Boolean, val userRole: String?) : BootState
}

@HiltViewModel
class BootBridgeViewModel @Inject constructor(
    private val tokenStore: TokenStore,
    private val json: Json,
) : ViewModel() {

    private val _state = MutableStateFlow<BootState>(BootState.Loading)
    val state: StateFlow<BootState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            // 4s safety timeout matches the boot-fix in mobile/app/_layout.tsx
            // — a hung EncryptedSharedPreferences read can never strand splash.
            val resolved = withTimeoutOrNull(BOOT_TIMEOUT_MS) { resolve() }
            _state.value = resolved ?: BootState.Ready(authenticated = false, userRole = null)

            // After bootstrap, follow userIdFlow so a refresh-failure-driven
            // [TokenStore.clear] (via SessionController) flips AuthGuard back
            // to the unauthenticated start destination without restart.
            tokenStore.userIdFlow
                .drop(1)
                .distinctUntilChanged()
                .collect { userId ->
                    _state.value = if (userId.isNullOrBlank()) {
                        BootState.Ready(authenticated = false, userRole = null)
                    } else {
                        BootState.Ready(authenticated = true, userRole = parseRole(tokenStore.userJson()))
                    }
                }
        }
    }

    private suspend fun resolve(): BootState.Ready {
        val userId = tokenStore.userId()
        if (userId.isNullOrBlank()) return BootState.Ready(authenticated = false, userRole = null)
        val role = parseRole(tokenStore.userJson())
        return BootState.Ready(authenticated = true, userRole = role)
    }

    private fun parseRole(userJson: String?): String? {
        if (userJson.isNullOrBlank()) return null
        return try {
            json.decodeFromString(AuthUser.serializer(), userJson).role
        } catch (t: Throwable) {
            Timber.w(t, "boot: failed to decode cached user")
            null
        }
    }

    private companion object {
        const val BOOT_TIMEOUT_MS = 4_000L
    }
}
