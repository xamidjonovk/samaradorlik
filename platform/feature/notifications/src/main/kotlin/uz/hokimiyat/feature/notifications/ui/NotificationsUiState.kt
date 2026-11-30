package uz.hokimiyat.feature.notifications.ui

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError

/**
 * Screen state for `NotificationsScreen`. Mirrors the read scope of
 * `mobile/app/notifications.tsx`: the rendered list, the unread total
 * (server-truth, may be larger than what's loaded locally), and the usual
 * loading/refresh/error tri-state.
 *
 * Item taps fire through a callback in [NotificationsRoute] — the screen
 * itself stays stateless.
 */
data class NotificationsUiState(
    val items: List<NotificationListItem> = emptyList(),
    val unread: Int = 0,
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val isMarkingAllRead: Boolean = false,
    val error: AppError? = null,
)

/**
 * Flat row projection. Wire `type` is kept as a string so the screen layer
 * can drive icon/label resolution via lookup tables without spreading the
 * enum across modules — the backend is the source of truth and adds new
 * types ahead of mobile (see the wider list in `NotificationType`).
 *
 * `dataJson` is the raw payload backend stamps on each notification; row
 * taps decode it on demand to find a `task_id` etc. for routing.
 */
data class NotificationListItem(
    val id: String,
    val type: String,
    val title: String,
    val body: String,
    val isRead: Boolean,
    val createdAt: Instant,
    val dataJson: String?,
)
