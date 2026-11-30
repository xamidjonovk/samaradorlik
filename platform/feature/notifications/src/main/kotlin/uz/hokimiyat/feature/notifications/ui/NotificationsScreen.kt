package uz.hokimiyat.feature.notifications.ui

import android.text.format.DateUtils
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AssignmentTurnedIn
import androidx.compose.material.icons.outlined.BarChart
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.Warning
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import java.time.Instant
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless notifications inbox. Mirrors `mobile/app/notifications.tsx`:
 * header with unread badge + bulk-read action, pull-to-refresh list of
 * type-coloured rows, empty state with bell illustration, soft error banner.
 *
 * The mark-all-read action is gated on `unread > 0` to match mobile —
 * otherwise the header looks busy when there's nothing to clear.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NotificationsScreen(
    state: NotificationsUiState,
    onRefresh: () -> Unit,
    onMarkAllRead: () -> Unit,
    onItemClick: (NotificationListItem) -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            HeaderBar(
                unread = state.unread,
                isMarkingAllRead = state.isMarkingAllRead,
                onMarkAllRead = onMarkAllRead,
            )
            if (state.error != null && state.items.isEmpty() && !state.isLoading) {
                val fallback = stringResource(I18nR.string.notif_load_error)
                ErrorBanner(message = state.error.userMessage() ?: fallback, onRetry = onRefresh)
            }
            Box(modifier = Modifier.fillMaxSize()) {
                when {
                    state.isLoading && state.items.isEmpty() -> {
                        CircularProgressIndicator(modifier = Modifier.align(Alignment.Center))
                    }
                    else -> NotificationsList(
                        items = state.items,
                        isRefreshing = state.isRefreshing,
                        onRefresh = onRefresh,
                        onItemClick = onItemClick,
                    )
                }
            }
        }
    }
}

@Composable
private fun HeaderBar(
    unread: Int,
    isMarkingAllRead: Boolean,
    onMarkAllRead: () -> Unit,
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(I18nR.string.notif_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
            Spacer(Modifier.size(8.dp))
            if (unread > 0) {
                val sem = HokimiyatColors.semantic
                Surface(
                    color = sem.dangerContainer,
                    contentColor = sem.danger,
                    shape = RoundedCornerShape(50),
                ) {
                    Text(
                        text = if (unread > 99) "99+" else unread.toString(),
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                    )
                }
            }
            Spacer(Modifier.weight(1f))
            if (unread > 0) {
                Surface(
                    color = MaterialTheme.colorScheme.primaryContainer,
                    contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                    shape = RoundedCornerShape(50),
                    modifier = Modifier.clickable(
                        enabled = !isMarkingAllRead,
                        onClick = onMarkAllRead,
                    ),
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                    ) {
                        if (isMarkingAllRead) {
                            CircularProgressIndicator(
                                strokeWidth = 2.dp,
                                modifier = Modifier.size(12.dp),
                            )
                            Spacer(Modifier.size(6.dp))
                        }
                        Text(
                            text = stringResource(I18nR.string.notif_mark_all_read),
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = biasedWeight(FontWeight.SemiBold),
                        )
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun NotificationsList(
    items: List<NotificationListItem>,
    isRefreshing: Boolean,
    onRefresh: () -> Unit,
    onItemClick: (NotificationListItem) -> Unit,
) {
    PullToRefreshBox(
        isRefreshing = isRefreshing,
        onRefresh = onRefresh,
        modifier = Modifier.fillMaxSize(),
    ) {
        if (items.isEmpty()) {
            EmptyState()
        } else {
            // Bottom padding clears the floating tab bar (120dp gutter, matching
            // the task list) PLUS the system nav-bar inset, so the last row is
            // never hidden behind the bar.
            val navBottom = WindowInsets.navigationBars
                .asPaddingValues()
                .calculateBottomPadding()
            LazyColumn(
                contentPadding = PaddingValues(
                    start = 12.dp,
                    end = 12.dp,
                    top = 12.dp,
                    bottom = 120.dp + navBottom,
                ),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                items(items, key = { it.id }) { item ->
                    NotificationRow(item = item, onClick = { onItemClick(item) })
                }
            }
        }
    }
}

@Composable
private fun NotificationRow(
    item: NotificationListItem,
    onClick: () -> Unit,
) {
    val meta = metaFor(item.type)
    val borderColor = if (item.isRead) {
        MaterialTheme.colorScheme.outlineVariant
    } else {
        MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)
    }
    val rowBg = if (item.isRead) {
        MaterialTheme.colorScheme.surface
    } else {
        MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.25f)
    }
    Surface(
        color = rowBg,
        shape = scaledRadius(14.dp),
        border = BorderStroke(1.dp, borderColor),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
    ) {
        Row(modifier = Modifier.padding(12.dp)) {
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(scaledRadius(12.dp))
                    .background(meta.background),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = meta.icon,
                    contentDescription = null,
                    tint = meta.foreground,
                )
            }
            Spacer(Modifier.size(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.Top) {
                    Text(
                        text = item.title,
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = if (item.isRead) FontWeight.Medium else FontWeight.SemiBold,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                    if (!item.isRead) {
                        Spacer(Modifier.size(8.dp))
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(MaterialTheme.colorScheme.primary),
                        )
                    }
                }
                if (item.body.isNotBlank()) {
                    Spacer(Modifier.size(4.dp))
                    Text(
                        text = item.body,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                Spacer(Modifier.size(6.dp))
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Surface(
                        color = meta.pillBackground,
                        contentColor = meta.foreground,
                        shape = RoundedCornerShape(50),
                    ) {
                        Text(
                            text = stringResource(meta.labelRes),
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = biasedWeight(FontWeight.Medium),
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                        )
                    }
                    Text(
                        text = DateUtils.getRelativeTimeSpanString(
                            item.createdAt.toEpochMilli(),
                            System.currentTimeMillis(),
                            DateUtils.MINUTE_IN_MILLIS,
                            DateUtils.FORMAT_ABBREV_RELATIVE,
                        ).toString(),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}

@Composable
private fun EmptyState() {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 24.dp, vertical = 64.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Top,
    ) {
        Box(
            modifier = Modifier
                .size(56.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Outlined.Notifications,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Spacer(Modifier.height(12.dp))
        Text(
            text = stringResource(I18nR.string.notif_empty),
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            text = stringResource(I18nR.string.notif_empty_hint),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun ErrorBanner(message: String, onRetry: () -> Unit) {
    val sem = HokimiyatColors.semantic
    Surface(
        color = sem.dangerContainer,
        contentColor = sem.danger,
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onRetry),
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
        )
    }
}

private data class TypeMeta(
    val icon: ImageVector,
    val background: Color,
    val foreground: Color,
    val pillBackground: Color,
    val labelRes: Int,
)

private fun metaFor(type: String): TypeMeta = when (type) {
    "task_assigned",
    "task_status_changed" -> TypeMeta(
        icon = Icons.Outlined.AssignmentTurnedIn,
        background = INDIGO_BG,
        foreground = INDIGO_FG,
        pillBackground = INDIGO_BG,
        labelRes = I18nR.string.notif_type_task,
    )
    "task_completed" -> TypeMeta(
        icon = Icons.Outlined.CheckCircle,
        background = EMERALD_BG,
        foreground = EMERALD_FG,
        pillBackground = EMERALD_BG,
        labelRes = I18nR.string.notif_type_task,
    )
    "deadline_48h",
    "deadline_24h",
    "deadline_request_created" -> TypeMeta(
        icon = Icons.Outlined.Schedule,
        background = AMBER_BG,
        foreground = AMBER_FG,
        pillBackground = AMBER_BG,
        labelRes = I18nR.string.notif_type_deadline,
    )
    "deadline_missed",
    "deadline_request_rejected" -> TypeMeta(
        icon = Icons.Outlined.Warning,
        background = ROSE_BG,
        foreground = ROSE_FG,
        pillBackground = ROSE_BG,
        labelRes = I18nR.string.notif_type_deadline,
    )
    "blocker_created" -> TypeMeta(
        icon = Icons.Outlined.Warning,
        background = ROSE_BG,
        foreground = ROSE_FG,
        pillBackground = ROSE_BG,
        labelRes = I18nR.string.notif_type_blocker,
    )
    // samaradorlik-6fo: Gemini judged a response irrelevant — executor resubmit.
    "response_irrelevant" -> TypeMeta(
        icon = Icons.Outlined.Warning,
        background = ROSE_BG,
        foreground = ROSE_FG,
        pillBackground = ROSE_BG,
        labelRes = I18nR.string.notif_type_task,
    )
    "blocker_resolved" -> TypeMeta(
        icon = Icons.Outlined.CheckCircle,
        background = EMERALD_BG,
        foreground = EMERALD_FG,
        pillBackground = EMERALD_BG,
        labelRes = I18nR.string.notif_type_blocker,
    )
    "deadline_request_approved" -> TypeMeta(
        icon = Icons.Outlined.CheckCircle,
        background = EMERALD_BG,
        foreground = EMERALD_FG,
        pillBackground = EMERALD_BG,
        labelRes = I18nR.string.notif_type_request,
    )
    "new_comment" -> TypeMeta(
        icon = Icons.Outlined.ChatBubbleOutline,
        background = SKY_BG,
        foreground = SKY_FG,
        pillBackground = SKY_BG,
        labelRes = I18nR.string.notif_type_comment,
    )
    "weekly_digest" -> TypeMeta(
        icon = Icons.Outlined.BarChart,
        background = VIOLET_BG,
        foreground = VIOLET_FG,
        pillBackground = VIOLET_BG,
        labelRes = I18nR.string.notif_type_digest,
    )
    "score_changed" -> TypeMeta(
        icon = Icons.Outlined.BarChart,
        background = VIOLET_BG,
        foreground = VIOLET_FG,
        pillBackground = VIOLET_BG,
        labelRes = I18nR.string.notif_type_score,
    )
    "report_ready" -> TypeMeta(
        icon = Icons.Outlined.BarChart,
        background = SKY_BG,
        foreground = SKY_FG,
        pillBackground = SKY_BG,
        labelRes = I18nR.string.notif_type_report,
    )
    "manual.broadcast" -> TypeMeta(
        icon = Icons.Outlined.Notifications,
        background = SLATE_BG,
        foreground = SLATE_FG,
        pillBackground = SLATE_BG,
        labelRes = I18nR.string.notif_type_broadcast,
    )
    else -> TypeMeta(
        icon = Icons.Outlined.Notifications,
        background = SLATE_BG,
        foreground = SLATE_FG,
        pillBackground = SLATE_BG,
        labelRes = I18nR.string.notif_type_other,
    )
}

// Mirrors mobile/app/notifications.tsx Tailwind palette so the two clients
// look the same when you swipe between platforms during QA.
private val INDIGO_BG = Palette.Indigo100
private val INDIGO_FG = Palette.Indigo700
private val EMERALD_BG = Palette.Emerald100
private val EMERALD_FG = Palette.Emerald700
private val AMBER_BG = Palette.Amber100
private val AMBER_FG = Palette.Amber700
private val ROSE_BG = Palette.Rose100
private val ROSE_FG = Palette.Rose700
private val SKY_BG = Palette.Sky100
private val SKY_FG = Palette.Sky700
private val VIOLET_BG = Palette.Violet100
private val VIOLET_FG = Palette.Violet700
private val SLATE_BG = Palette.Slate200
private val SLATE_FG = Palette.Slate700

@Preview(showBackground = true)
@Composable
private fun NotificationsScreenPreview() {
    HokimiyatTheme {
        val now = Instant.now()
        NotificationsScreen(
            state = NotificationsUiState(
                items = listOf(
                    NotificationListItem(
                        id = "1",
                        type = "task_assigned",
                        title = "Sizga yangi topshiriq tayinlandi",
                        body = "Sentyabr oyiga hisobot tayyorlash",
                        isRead = false,
                        createdAt = now.minusSeconds(300),
                        dataJson = """{"task_id":"abc"}""",
                    ),
                    NotificationListItem(
                        id = "2",
                        type = "deadline_24h",
                        title = "Muddat 24 soatdan kam qoldi",
                        body = "Bo'lim ish rejasi muhokamasi",
                        isRead = true,
                        createdAt = now.minusSeconds(7_200),
                        dataJson = null,
                    ),
                ),
                unread = 1,
                isLoading = false,
            ),
            onRefresh = {},
            onMarkAllRead = {},
            onItemClick = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun NotificationsScreenEmptyPreview() {
    HokimiyatTheme {
        NotificationsScreen(
            state = NotificationsUiState(isLoading = false),
            onRefresh = {},
            onMarkAllRead = {},
            onItemClick = {},
        )
    }
}
