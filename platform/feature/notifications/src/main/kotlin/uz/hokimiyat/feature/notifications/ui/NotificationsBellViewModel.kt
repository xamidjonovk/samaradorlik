package uz.hokimiyat.feature.notifications.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.NotificationRepository

/**
 * Lightweight ViewModel for the global bell icon. Observes only the unread
 * count Flow — no list materialisation — so dropping the bell into multiple
 * screens stays cheap. The full inbox VM ([NotificationsViewModel]) keeps
 * its own subscription when the user opens the screen.
 */
@OptIn(ExperimentalCoroutinesApi::class)
@HiltViewModel
class NotificationsBellViewModel @Inject constructor(
    private val notificationRepository: NotificationRepository,
    private val authRepository: AuthRepository,
) : ViewModel() {

    private val userId = MutableStateFlow<String?>(null)

    init {
        viewModelScope.launch {
            userId.value = authRepository.currentUser()?.id
        }
    }

    val unread: StateFlow<Int> = userId
        .flatMapLatest { uid ->
            if (uid == null) flowOf(0)
            else notificationRepository.observeUnreadCount(uid)
        }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
            initialValue = 0,
        )

    private companion object {
        const val STOP_TIMEOUT_MS = 5_000L
    }
}
