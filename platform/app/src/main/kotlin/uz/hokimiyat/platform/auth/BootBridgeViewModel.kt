package uz.hokimiyat.platform.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.Json
import timber.log.Timber
import uz.hokimiyat.core.common.result.getOrNull
import uz.hokimiyat.core.data.repository.PermissionsRepository
import uz.hokimiyat.core.datastore.tokens.TokenStore
import uz.hokimiyat.core.network.api.AuthUser

sealed interface BootState {
    data object Loading : BootState
    data class Ready(
        val authenticated: Boolean,
        val userRole: String?,
        // Effective permission keys from /me/permissions. Drives the dynamic
        // tab bar + virtual-office gating. Fails closed: empty when the user is
        // unauthenticated or the fetch fails (offline / network blip), so an
        // ungranted user never sees the virtual office.
        val permissions: Set<String> = emptySet(),
    ) : BootState
}

@HiltViewModel
class BootBridgeViewModel @Inject constructor(
    private val tokenStore: TokenStore,
    private val permissionsRepository: PermissionsRepository,
    private val json: Json,
) : ViewModel() {

    private val _state = MutableStateFlow<BootState>(BootState.Loading)
    val state: StateFlow<BootState> = _state.asStateFlow()

    // Tracks the most recent permission-loading job so a new auth transition
    // cancels a stale fetch instead of letting it clobber fresh state.
    private var permissionsJob: Job? = null

    init {
        viewModelScope.launch {
            // 4s safety timeout matches the boot-fix in mobile/app/_layout.tsx
            // — a hung EncryptedSharedPreferences read can never strand splash.
            // Only the local cached-session read is timed here; the permission
            // fetch is deliberately OUT of this path (see loadPermissions) so a
            // slow / failed /me/permissions call can never time out the splash
            // or bounce an authenticated user to login.
            val resolved = withTimeoutOrNull(BOOT_TIMEOUT_MS) { resolve() }
            _state.value = resolved ?: BootState.Ready(authenticated = false, userRole = null)
            if ((resolved as? BootState.Ready)?.authenticated == true) loadPermissions()

            // After bootstrap, follow userIdFlow so a refresh-failure-driven
            // [TokenStore.clear] (via SessionController) flips AuthGuard back
            // to the unauthenticated start destination without restart.
            tokenStore.userIdFlow
                .drop(1)
                .distinctUntilChanged()
                .collect { userId ->
                    if (userId.isNullOrBlank()) {
                        permissionsJob?.cancel()
                        _state.value = BootState.Ready(authenticated = false, userRole = null)
                    } else {
                        // Flip to authenticated immediately from the cached
                        // session; permissions stream in afterward so the gate
                        // never blocks navigation on a network round-trip.
                        _state.value = BootState.Ready(
                            authenticated = true,
                            userRole = parseRole(tokenStore.userJson()),
                        )
                        loadPermissions()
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

    /**
     * Fetch /me/permissions off the boot critical path and patch the current
     * [BootState.Ready] when it lands. Retries a few times so a cold-start blip
     * (token not yet warm, transient network) self-heals without an app restart
     * — the earlier in-boot fetch made a single failure permanently hide the
     * virtual-office tab for a granted user.
     *
     * Fails open on the LAST attempt only after exhausting retries, leaving the
     * permission set empty (tab hidden) — but unlike before, a later successful
     * [loadPermissions] (e.g. on resume / re-login) recovers it.
     */
    private fun loadPermissions() {
        permissionsJob?.cancel()
        permissionsJob = viewModelScope.launch {
            repeat(PERMISSION_FETCH_ATTEMPTS) { attempt ->
                val perms = permissionsRepository.fetch().getOrNull()
                if (perms != null) {
                    val current = _state.value
                    if (current is BootState.Ready && current.authenticated) {
                        _state.value = current.copy(permissions = perms)
                    }
                    return@launch
                }
                if (attempt < PERMISSION_FETCH_ATTEMPTS - 1) {
                    delay(PERMISSION_RETRY_DELAY_MS)
                }
            }
            Timber.w("boot: /me/permissions failed after retries — gated features hidden until next fetch")
        }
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
        const val PERMISSION_FETCH_ATTEMPTS = 3
        const val PERMISSION_RETRY_DELAY_MS = 1_500L
    }
}
