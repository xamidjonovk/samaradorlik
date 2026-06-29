package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.ProfileRepository
import uz.hokimiyat.core.network.api.AuthUser

data class MoreProfileState(
    val user: AuthUser? = null,
)

@HiltViewModel
class MoreViewModel @Inject constructor(
    private val authRepository: AuthRepository,
    private val profileRepository: ProfileRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(MoreProfileState())
    val state: StateFlow<MoreProfileState> = _state.asStateFlow()

    init {
        refresh()
    }

    /** Show cached user immediately, then refresh from the server (avatar, edits). */
    fun refresh() {
        viewModelScope.launch {
            _state.value = MoreProfileState(user = authRepository.currentUser())
            val result = profileRepository.me()
            if (result is Result.Success) {
                _state.value = MoreProfileState(user = result.data)
            }
        }
    }

    /** Best-effort logout: server revoke + local wipe. Caller navigates. */
    fun signOut(onComplete: () -> Unit) {
        viewModelScope.launch {
            authRepository.logout()
            onComplete()
        }
    }
}
