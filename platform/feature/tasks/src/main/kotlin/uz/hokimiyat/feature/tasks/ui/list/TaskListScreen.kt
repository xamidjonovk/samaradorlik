package uz.hokimiyat.feature.tasks.ui.list

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Inbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless task list. Mirrors `mobile/app/tasks/index.tsx`: header summary
 * + spinner, debounced search field, status + priority chip rows, scrollable
 * card list with priority stripe, status pill, blocker badge, avatar stack.
 *
 * Pull-to-refresh wraps the list with Material3's `PullToRefreshBox` —
 * indicator anchored to the top so the chips bar doesn't jitter.
 */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun TaskListScreen(
    state: TaskListUiState,
    onStatusFilter: (TaskStatus?) -> Unit,
    onPriorityFilter: (TaskPriority?) -> Unit,
    onSearchQueryChange: (String) -> Unit,
    onRefresh: () -> Unit,
    onTaskClick: (String) -> Unit,
    onCreateTask: () -> Unit,
    canCreateTask: Boolean,
    modifier: Modifier = Modifier,
) {
    val listState = rememberLazyListState()
    val fabVisible = rememberFabVisibility(listState)

    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        // projects-fp0v: imePadding on the root container shrinks the lazy
        // column when the search field's keyboard opens, so the focused row
        // stays visible. The keyboard otherwise overlays the bottom of the
        // list because PullToRefreshBox doesn't insert a soft-input window.
        Box(modifier = Modifier.fillMaxSize().imePadding()) {
            Column(modifier = Modifier.fillMaxSize()) {
                FilterHeader(
                    isFetching = state.isRefreshing,
                    statusFilter = state.statusFilter,
                    priorityFilter = state.priorityFilter,
                    searchQuery = state.searchQuery,
                    onStatusFilter = onStatusFilter,
                    onPriorityFilter = onPriorityFilter,
                    onSearchQueryChange = onSearchQueryChange,
                )

                if (state.error != null && state.items.isEmpty() && !state.isLoading) {
                    val fallback = stringResource(I18nR.string.common_unexpected_error)
                    ErrorBanner(
                        message = state.error.userMessage() ?: fallback,
                        onRetry = onRefresh,
                    )
                }

                Box(modifier = Modifier.fillMaxSize()) {
                    when {
                        state.isLoading && state.items.isEmpty() -> {
                            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                                CircularProgressIndicator()
                            }
                        }
                        else -> TaskList(
                            items = state.items,
                            unreadCommentTaskIds = state.unreadCommentTaskIds,
                            isRefreshing = state.isRefreshing,
                            onRefresh = onRefresh,
                            onTaskClick = onTaskClick,
                            listState = listState,
                        )
                    }
                }
            }

            if (canCreateTask) {
                AnimatedVisibility(
                    visible = fabVisible,
                    enter = fadeIn() + slideInVertically { it },
                    exit = fadeOut() + slideOutVertically { it },
                    modifier = Modifier
                        .align(Alignment.BottomStart)
                        // FloatingTabBar lives in HokimiyatNavHost above the
                        // system nav inset: outer 12dp + 22dp FAB halo + 60dp
                        // bar surface + 12dp ≈ 106dp. Pad past that so the
                        // FAB clears the bar on every device.
                        .navigationBarsPadding()
                        .padding(start = 20.dp, bottom = 120.dp),
                ) {
                    ExtendedFloatingActionButton(
                        onClick = onCreateTask,
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary,
                        icon = {
                            Icon(
                                imageVector = Icons.Outlined.Add,
                                contentDescription = null,
                            )
                        },
                        text = {
                            Text(
                                text = stringResource(I18nR.string.nav_task_new),
                                fontWeight = FontWeight.SemiBold,
                            )
                        },
                    )
                }
            }
        }
    }
}

/**
 * Hides the FAB while the user scrolls down, shows it on scroll-up and
 * whenever the list is parked at the top. Reads `LazyListState` via
 * `snapshotFlow` so direction tracking happens off the composition.
 */
@Composable
private fun rememberFabVisibility(listState: LazyListState): Boolean {
    var visible by remember { mutableStateOf(true) }
    LaunchedEffect(listState) {
        var prevIndex = listState.firstVisibleItemIndex
        var prevOffset = listState.firstVisibleItemScrollOffset
        snapshotFlow {
            listState.firstVisibleItemIndex to listState.firstVisibleItemScrollOffset
        }
            .distinctUntilChanged()
            .collect { (index, offset) ->
                val atTop = index == 0 && offset == 0
                visible = when {
                    atTop -> true
                    index > prevIndex || (index == prevIndex && offset > prevOffset) -> false
                    else -> true
                }
                prevIndex = index
                prevOffset = offset
            }
    }
    return visible
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun FilterHeader(
    isFetching: Boolean,
    statusFilter: TaskStatus?,
    priorityFilter: TaskPriority?,
    searchQuery: String,
    onStatusFilter: (TaskStatus?) -> Unit,
    onPriorityFilter: (TaskPriority?) -> Unit,
    onSearchQueryChange: (String) -> Unit,
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            // projects-l8er.2: top-of-list create button removed — the
            // floating tab bar's center FAB is the single create-task entry
            // point. Lone fetch spinner kept so refreshes stay visible.
            if (isFetching) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        modifier = Modifier.size(14.dp),
                    )
                }
            }

            OutlinedTextField(
                value = searchQuery,
                onValueChange = onSearchQueryChange,
                placeholder = { Text(stringResource(I18nR.string.tasks_list_search)) },
                singleLine = true,
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 44.dp),
            )

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                FilterChip(
                    label = stringResource(I18nR.string.tasks_list_all_statuses),
                    active = statusFilter == null,
                    onClick = { onStatusFilter(null) },
                )
                STATUS_FILTER_CHIPS.forEach { status ->
                    val colors = statusChipColors(status)
                    FilterChip(
                        label = statusLabel(status),
                        active = statusFilter == status,
                        activeBg = colors.background,
                        activeFg = colors.foreground,
                        onClick = { onStatusFilter(if (statusFilter == status) null else status) },
                    )
                }
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                PRIORITY_FILTER_CHIPS.forEach { priority ->
                    val colors = priorityChipColors(priority)
                    FilterChip(
                        label = priorityLabel(priority),
                        active = priorityFilter == priority,
                        activeBg = colors.background,
                        activeFg = colors.foreground,
                        onClick = {
                            onPriorityFilter(if (priorityFilter == priority) null else priority)
                        },
                    )
                }
                if (priorityFilter != null) {
                    FilterChip(
                        label = stringResource(I18nR.string.tasks_list_clear_priority),
                        active = false,
                        onClick = { onPriorityFilter(null) },
                    )
                }
            }
        }
    }
}

@Composable
private fun FilterChip(
    label: String,
    active: Boolean,
    onClick: () -> Unit,
    activeBg: Color = MaterialTheme.colorScheme.primary,
    activeFg: Color = MaterialTheme.colorScheme.onPrimary,
) {
    val bg = if (active) activeBg else MaterialTheme.colorScheme.surface
    val fg = if (active) activeFg else MaterialTheme.colorScheme.onSurfaceVariant
    val borderColor = if (active) Color.Transparent else MaterialTheme.colorScheme.outlineVariant
    Surface(
        color = bg,
        contentColor = fg,
        shape = RoundedCornerShape(50),
        border = BorderStroke(1.dp, borderColor),
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TaskList(
    items: List<TaskListItem>,
    unreadCommentTaskIds: Set<String>,
    isRefreshing: Boolean,
    onRefresh: () -> Unit,
    onTaskClick: (String) -> Unit,
    listState: LazyListState,
) {
    PullToRefreshBox(
        isRefreshing = isRefreshing,
        onRefresh = onRefresh,
        modifier = Modifier.fillMaxSize(),
    ) {
        if (items.isEmpty()) {
            EmptyState()
        } else {
            LazyColumn(
                state = listState,
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                items(items, key = { it.id }) { item ->
                    TaskRow(
                        item = item,
                        hasUnreadComment = item.id in unreadCommentTaskIds,
                        onClick = { onTaskClick(item.id) },
                    )
                }
            }
        }
    }
}

@Composable
private fun TaskRow(item: TaskListItem, hasUnreadComment: Boolean, onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(
            1.dp,
            MaterialTheme.colorScheme.outlineVariant,
        ),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .heightIn(min = 60.dp)
                    .background(priorityStripeColor(item.priority)),
            )
            Column(
                modifier = Modifier
                    .padding(12.dp)
                    .fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.Top,
                ) {
                    DirectionMarker(direction = item.direction)
                    Text(
                        text = item.title,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onSurface,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                    DeadlineLabel(deadline = item.deadline, isOverdue = item.isOverdue())
                }

                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    val statusColors = statusChipColors(item.status)
                    Pill(
                        text = statusLabel(item.status),
                        background = statusColors.background,
                        foreground = statusColors.foreground,
                    )
                    if (item.activeBlockerCount > 0) {
                        val sem = HokimiyatColors.semantic
                        Pill(
                            text = "⚠ ${item.activeBlockerCount}",
                            background = sem.dangerContainer,
                            foreground = sem.danger,
                        )
                    }
                    if (item.commentCount > 0) {
                        CommentBadge(
                            count = item.commentCount,
                            unread = hasUnreadComment,
                        )
                    }
                    Spacer(Modifier.weight(1f))
                    AssigneeStack(item.assignees)
                }
                FlagChipRow(flags = item.flags)
            }
        }
    }
}

@Composable
private fun DirectionMarker(direction: TaskDirection) {
    // projects-wtrk: small leading marker so users separate work delegated
    // to them (inbound) from work they delegated to others (outgoing) at a
    // glance. Hidden when the viewer is neither creator nor assignee — keeps
    // the admin/observer view uncluttered.
    if (direction == TaskDirection.None) return
    val sem = HokimiyatColors.semantic
    val scheme = MaterialTheme.colorScheme
    val (label, bg, fg) = when (direction) {
        TaskDirection.Outgoing ->
            Triple("↑", scheme.primaryContainer, scheme.onPrimaryContainer)
        TaskDirection.Inbound, TaskDirection.Self ->
            Triple("↓", sem.successContainer, sem.success)
        TaskDirection.None -> return
    }
    Surface(
        color = bg,
        contentColor = fg,
        shape = RoundedCornerShape(4.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
            fontWeight = FontWeight.Bold,
        )
    }
}

@Composable
private fun DeadlineLabel(deadline: Instant?, isOverdue: Boolean) {
    val color = if (isOverdue) HokimiyatColors.semantic.danger
    else MaterialTheme.colorScheme.onSurfaceVariant
    val prefix = if (isOverdue) "⚠ " else ""
    Text(
        text = prefix + formatDeadline(deadline),
        style = MaterialTheme.typography.labelSmall,
        color = color,
        fontWeight = FontWeight.Medium,
    )
}

/**
 * projects-raq5: comment count chip + unread dot. The dot is purely
 * client-derived (last_comment_at vs locally-stored last-seen-at) — backend
 * has no read tracking. Uses a Box overlay so the dot lifts into the row's
 * negative margin without expanding the row's vertical metrics.
 */
@Composable
private fun CommentBadge(count: Int, unread: Boolean) {
    val scheme = MaterialTheme.colorScheme
    Box {
        Pill(
            text = "💬 $count",
            background = scheme.surfaceVariant,
            foreground = scheme.onSurfaceVariant,
        )
        if (unread) {
            Box(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .offset(x = 2.dp, y = (-2).dp)
                    .size(8.dp)
                    .background(HokimiyatColors.semantic.danger, CircleShape),
            )
        }
    }
}

@Composable
private fun Pill(text: String, background: Color, foreground: Color) {
    Surface(
        color = background,
        contentColor = foreground,
        shape = RoundedCornerShape(50),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
        )
    }
}

@Composable
private fun AssigneeStack(assignees: List<TaskAssigneeChip>) {
    Row {
        assignees.take(MAX_VISIBLE_ASSIGNEES).forEachIndexed { index, chip ->
            AvatarBadge(
                initial = chip.initial,
                background = MaterialTheme.colorScheme.primary,
                foreground = MaterialTheme.colorScheme.onPrimary,
                offsetIndex = index,
            )
        }
        val overflow = assignees.size - MAX_VISIBLE_ASSIGNEES
        if (overflow > 0) {
            AvatarBadge(
                initial = "+$overflow",
                background = MaterialTheme.colorScheme.surfaceVariant,
                foreground = MaterialTheme.colorScheme.onSurfaceVariant,
                offsetIndex = MAX_VISIBLE_ASSIGNEES,
            )
        }
    }
}

@Composable
private fun AvatarBadge(
    initial: String,
    background: Color,
    foreground: Color,
    offsetIndex: Int,
) {
    Box(
        modifier = Modifier
            .offset(x = if (offsetIndex == 0) 0.dp else (-6 * offsetIndex).dp)
            .size(24.dp)
            .clip(CircleShape)
            .background(background),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = initial,
            style = MaterialTheme.typography.labelSmall,
            color = foreground,
            fontWeight = FontWeight.Bold,
        )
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
                imageVector = Icons.Outlined.Inbox,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Spacer(Modifier.height(12.dp))
        Text(
            text = stringResource(I18nR.string.tasks_list_empty),
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            text = stringResource(I18nR.string.tasks_list_empty_hint),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun ErrorBanner(message: String, onRetry: () -> Unit) {
    val danger = HokimiyatColors.semantic.danger
    val container = HokimiyatColors.semantic.dangerContainer
    Surface(
        color = container,
        contentColor = danger,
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

private fun TaskListItem.isOverdue(): Boolean {
    val dl = deadline ?: return false
    return status != TaskStatus.Completed && dl.isBefore(Instant.now())
}

@Composable
private fun formatDeadline(deadline: Instant?): String {
    if (deadline == null) return stringResource(I18nR.string.common_dash)
    val now = Instant.now()
    val diff = Duration.between(now, deadline)
    val absDays = kotlin.math.abs(diff.toDays())
    return when {
        absDays < 1 -> {
            val hours = kotlin.math.abs(diff.toHours())
            "${hours}${stringResource(I18nR.string.common_unit_hour)}"
        }
        absDays < 7 -> "${diff.toDays()}${stringResource(I18nR.string.common_unit_day)}"
        else -> deadline.atZone(ZoneId.systemDefault()).format(DATE_FMT)
    }
}

private val DATE_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("dd MMM", Locale.getDefault())

private const val MAX_VISIBLE_ASSIGNEES = 3

@Preview(showBackground = true)
@Composable
private fun TaskListScreenPopulatedPreview() {
    HokimiyatTheme {
        TaskListScreen(
            state = TaskListUiState(
                isLoading = false,
                total = 12,
                items = listOf(
                    TaskListItem(
                        id = "1",
                        title = "Sentyabr oyiga hisobot tayyorlash",
                        status = TaskStatus.InProgress,
                        priority = TaskPriority.High,
                        deadline = Instant.now().plus(Duration.ofHours(6)),
                        activeBlockerCount = 0,
                        flags = emptyList(),
                        assignees = listOf(
                            TaskAssigneeChip("u1", "A"),
                            TaskAssigneeChip("u2", "B"),
                        ),
                    ),
                    TaskListItem(
                        id = "2",
                        title = "Bo'lim ish rejasi muhokamasi",
                        status = TaskStatus.InProgress,
                        priority = TaskPriority.Medium,
                        deadline = Instant.now().minus(Duration.ofHours(3)),
                        activeBlockerCount = 2,
                        flags = listOf(TaskFlag.Blocked, TaskFlag.Delayed),
                        assignees = (1..5).map { TaskAssigneeChip("u$it", "X") },
                    ),
                ),
            ),
            onStatusFilter = {},
            onPriorityFilter = {},
            onSearchQueryChange = {},
            onRefresh = {},
            onTaskClick = {},
            onCreateTask = {},
            canCreateTask = true,
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun TaskListScreenEmptyPreview() {
    HokimiyatTheme {
        TaskListScreen(
            state = TaskListUiState(isLoading = false),
            onStatusFilter = {},
            onPriorityFilter = {},
            onSearchQueryChange = {},
            onRefresh = {},
            onTaskClick = {},
            onCreateTask = {},
            canCreateTask = false,
        )
    }
}
