package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.network.api.AuthUser

data class MoreProfileState(
    val user: AuthUser? = null,
)

@HiltViewModel
class MoreViewModel @Inject constructor(
    private val authRepository: AuthRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(MoreProfileState())
    val state: StateFlow<MoreProfileState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            _state.value = MoreProfileState(user = authRepository.currentUser())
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
