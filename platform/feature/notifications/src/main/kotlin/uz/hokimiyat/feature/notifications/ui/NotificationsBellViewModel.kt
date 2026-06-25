package uz.hokimiyat.feature.notifications.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.stateIn
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.NotificationRepository

/**
 * Lightweight ViewModel for the global bell icon. Observes only the unread
 * count Flow — no list materialisation — so dropping the bell into multiple
 * screens stays cheap. The full inbox VM ([NotificationsViewModel]) keeps
 * its own subscription when the user opens the screen.
 *
 * Subscribes to [AuthRepository.userIdFlow] so a logout/login (different
 * account) flips the badge to the new user's count without recreating the
 * VM — when the bell sits in the activity-scoped FloatingTabBar it would
 * otherwise hold user A's id past sign-out.
 */
@OptIn(ExperimentalCoroutinesApi::class)
@HiltViewModel
class NotificationsBellViewModel @Inject constructor(
    private val notificationRepository: NotificationRepository,
    authRepository: AuthRepository,
) : ViewModel() {

    val unread: StateFlow<Int> = authRepository.userIdFlow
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
