package uz.hokimiyat.feature.notifications.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.NotificationRepository
import uz.hokimiyat.core.database.entity.NotificationEntity
import uz.hokimiyat.core.push.notify.PushTrayController

/**
 * Stateful backing for [NotificationsScreen].
 *
 * Wiring:
 *   - The cached user id is resolved once on init from [AuthRepository]; the
 *     repository Flow is restarted via flatMapLatest when it lands so the
 *     initial empty render flips to the user's inbox without a manual refresh.
 *   - Server-truth unread count comes from [NotificationRepository.observeUnreadCount]
 *     (combine of Dao + last server response), so the header badge stays
 *     accurate even when only the first page is loaded.
 *   - Mark-all-read fans out: server call → Room write-through → tray clear.
 *     Tray clear lives at the ViewModel boundary because [PushTrayController]
 *     touches Android NotificationManager and we want the side effect to
 *     follow only successful server confirmation.
 */
@OptIn(ExperimentalCoroutinesApi::class)
@HiltViewModel
class NotificationsViewModel @Inject constructor(
    private val notificationRepository: NotificationRepository,
    private val authRepository: AuthRepository,
    private val pushTrayController: PushTrayController,
) : ViewModel() {

    private val userId = MutableStateFlow<String?>(null)
    private val cachedItems = MutableStateFlow<List<NotificationEntity>?>(null)
    private val errorState = MutableStateFlow<AppError?>(null)
    private val isRefreshing = MutableStateFlow(false)
    private val isMarkingAllRead = MutableStateFlow(false)

    private val unreadFlow: Flow<Int> = userId.flatMapLatest { uid ->
        if (uid == null) flowOf(0) else notificationRepository.observeUnreadCount(uid)
    }

    init {
        viewModelScope.launch {
            // Auth user is decoded from EncryptedSharedPreferences — cheap, but
            // suspending. Setting userId triggers the repo subscription below.
            val resolved = authRepository.currentUser()?.id
            userId.value = resolved
        }

        userId
            .flatMapLatest { uid ->
                if (uid == null) flowOf<Result<List<NotificationEntity>>>(Result.Success(emptyList()))
                else notificationRepository.observeForUser(uid)
            }
            .onEach { result ->
                when (result) {
                    is Result.Success -> {
                        cachedItems.value = result.data
                        errorState.value = null
                    }
                    is Result.Failure -> errorState.value = result.error
                }
                isRefreshing.value = false
            }
            .launchIn(viewModelScope)
    }

    val state: StateFlow<NotificationsUiState> = combine(
        cachedItems,
        unreadFlow,
        isRefreshing,
        isMarkingAllRead,
        errorState,
    ) { items, unread, refreshing, markingAll, error ->
        NotificationsUiState(
            items = items.orEmpty().map(NotificationEntity::toListItem),
            unread = unread,
            isLoading = items == null && error == null,
            isRefreshing = refreshing,
            isMarkingAllRead = markingAll,
            error = error,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
        initialValue = NotificationsUiState(),
    )

    fun refresh() {
        if (isRefreshing.value) return
        val uid = userId.value ?: return
        isRefreshing.value = true
        viewModelScope.launch {
            notificationRepository.loadPage(page = 1)
                .onSuccess { errorState.value = null }
                .onFailure { errorState.value = it }
            isRefreshing.value = false
        }
    }

    /** Optimistic-by-cache mark-read. Server call writes through to Room. */
    fun markRead(id: String) {
        viewModelScope.launch {
            notificationRepository.markRead(id)
                .onFailure { errorState.value = it }
        }
    }

    fun markAllRead() {
        if (isMarkingAllRead.value) return
        val uid = userId.value ?: return
        isMarkingAllRead.value = true
        viewModelScope.launch {
            notificationRepository.markAllRead(uid)
                .onSuccess {
                    errorState.value = null
                    // Mirror mobile/src/lib/push.ts dismissAllTrayNotifications:
                    // server truth says zero unread, so any tray entries are
                    // now stale and the launcher badge should follow.
                    pushTrayController.dismissAll()
                }
                .onFailure { errorState.value = it }
            isMarkingAllRead.value = false
        }
    }

    private companion object {
        const val STOP_TIMEOUT_MS = 5_000L
    }
}

private fun NotificationEntity.toListItem(): NotificationListItem = NotificationListItem(
    id = id,
    type = type,
    title = title,
    body = body,
    isRead = isRead,
    createdAt = createdAt,
    dataJson = dataJson,
)
