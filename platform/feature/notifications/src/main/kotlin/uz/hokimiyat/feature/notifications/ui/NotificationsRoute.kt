package uz.hokimiyat.feature.notifications.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

/**
 * Stateful entry point for [NotificationsScreen]. Owns the [NotificationsViewModel]
 * and translates row taps into navigation events. Routing rules mirror
 * `mobile/app/notifications.tsx#routeFor`: most types carry a `task_id` in
 * the payload and route to the task detail; report-ready jumps to reports;
 * digest/score events jump to the dashboard. Unknown types fall through.
 */
@Composable
fun NotificationsRoute(
    onTaskClick: (taskId: String) -> Unit,
    onOpenReports: () -> Unit,
    onOpenDashboard: () -> Unit,
    viewModel: NotificationsViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    NotificationsScreen(
        state = state,
        onRefresh = viewModel::refresh,
        onMarkAllRead = viewModel::markAllRead,
        onItemClick = { item ->
            if (!item.isRead) viewModel.markRead(item.id)
            when (val target = routeFor(item)) {
                is NotificationTarget.Task -> onTaskClick(target.id)
                NotificationTarget.Reports -> onOpenReports()
                NotificationTarget.Dashboard -> onOpenDashboard()
                NotificationTarget.None -> Unit
            }
        },
    )
}

private sealed interface NotificationTarget {
    data class Task(val id: String) : NotificationTarget
    data object Reports : NotificationTarget
    data object Dashboard : NotificationTarget
    data object None : NotificationTarget
}

private val routingJson = Json { ignoreUnknownKeys = true; isLenient = true }

private fun routeFor(item: NotificationListItem): NotificationTarget = when (item.type) {
    "task_assigned",
    "task_status_changed",
    "task_completed",
    "deadline_48h",
    "deadline_24h",
    "deadline_missed",
    "new_comment",
    "blocker_created",
    "blocker_resolved",
    "deadline_request_created",
    "deadline_request_approved",
    "deadline_request_rejected",
    // samaradorlik-6fo: executor taps the "revise response" prompt → task detail.
    "response_irrelevant" -> taskIdFrom(item.dataJson)
        ?.let(NotificationTarget::Task)
        ?: NotificationTarget.None
    "report_ready" -> NotificationTarget.Reports
    "weekly_digest",
    "score_changed" -> NotificationTarget.Dashboard
    else -> NotificationTarget.None
}

private fun taskIdFrom(dataJson: String?): String? {
    val raw = dataJson?.takeIf { it.isNotBlank() } ?: return null
    return try {
        val obj = routingJson.parseToJsonElement(raw) as? JsonObject ?: return null
        obj["task_id"]?.jsonPrimitive?.contentOrNull?.takeIf { it.isNotBlank() }
    } catch (_: IllegalArgumentException) {
        null
    }
}
