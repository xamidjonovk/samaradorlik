package uz.hokimiyat.feature.tasks.ui.list

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.navigationBars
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
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.pluralStringResource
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
import uz.hokimiyat.core.designsystem.theme.CardShape
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.VoicelyBrush
import uz.hokimiyat.core.designsystem.theme.customBorder
import uz.hokimiyat.core.designsystem.component.DeadlineLabel
import uz.hokimiyat.core.designsystem.component.DeadlineUnit
import uz.hokimiyat.core.designsystem.theme.roleWeight
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.WeightRole
import uz.hokimiyat.core.designsystem.theme.biasedWeight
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
    // Collapsing header: greeting + search hide when the user scrolls the list
    // up (reading down), and reappear on a downward scroll / at rest. Driven by
    // a NestedScrollConnection reading raw scroll deltas — NOT the list's item
    // offset — so the header can't feed back into the scroll and "follow" the
    // finger. It flips only once a gesture crosses a distance threshold.
    var headerExpanded by remember { mutableStateOf(true) }
    val headerScroll = rememberHeaderScrollConnection(
        atTop = { listState.firstVisibleItemIndex == 0 && listState.firstVisibleItemScrollOffset == 0 },
        onExpandedChange = { headerExpanded = it },
    )
    var searchFocused by remember { mutableStateOf(false) }
    val searchActive = searchFocused || state.searchQuery.isNotEmpty()

    // When the soft keyboard is dismissed (back gesture / IME hide) while the
    // search field holds focus, drop focus too so the field returns to its
    // resting (collapsed) position instead of staying focused with no keyboard.
    val imeVisible = WindowInsets.isImeVisible
    val focusManager = LocalFocusManager.current
    LaunchedEffect(imeVisible) {
        if (!imeVisible && searchFocused) {
            focusManager.clearFocus()
        }
    }

    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        // projects-fp0v: imePadding on the root container shrinks the lazy
        // column when the search field's keyboard opens, so the focused row
        // stays visible. The keyboard otherwise overlays the bottom of the
        // list because PullToRefreshBox doesn't insert a soft-input window.
        Box(
            modifier = Modifier
                .fillMaxSize()
                .imePadding()
                .nestedScroll(headerScroll),
        ) {
            Column(modifier = Modifier.fillMaxSize()) {
                FilterHeader(
                    greetingName = state.greetingName,
                    avatarInitial = state.avatarInitial,
                    isFetching = state.isRefreshing,
                    statusFilter = state.statusFilter,
                    priorityFilter = state.priorityFilter,
                    searchQuery = state.searchQuery,
                    headerExpanded = headerExpanded,
                    searchActive = searchActive,
                    onSearchFocusChange = { searchFocused = it },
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
                                fontWeight = biasedWeight(FontWeight.SemiBold),
                            )
                        },
                    )
                }
            }
        }
    }
}

/**
 * Whether the collapsible header (greeting + search) is expanded. Expanded when
 * the list is at the top or the user is scrolling DOWN (revealing content above);
 * collapses when the user scrolls UP to read further down the list. Mirrors the
 * FAB visibility heuristic but tuned for the header.
 */
@Composable
private fun rememberHeaderScrollConnection(
    atTop: () -> Boolean,
    onExpandedChange: (Boolean) -> Unit,
): NestedScrollConnection {
    return remember(onExpandedChange) {
        object : NestedScrollConnection {
            // Running sum of scroll delta in the current direction. Sign convention:
            // available.y < 0 = finger dragged up = list scrolls down (reading
            // further) → we want to COLLAPSE; available.y > 0 = drag down (heading
            // back to top) → EXPAND. The header never writes back into the scroll,
            // so there is no feedback loop with its own height animation.
            private var accumulated = 0f

            override fun onPreScroll(available: Offset, source: NestedScrollSource): Offset {
                val dy = available.y
                if (dy == 0f) return Offset.Zero

                // At the very top the header is always fully shown; reset so the
                // next downward drag has to travel the full threshold to collapse.
                if (atTop() && dy > 0f) {
                    accumulated = 0f
                    onExpandedChange(true)
                    return Offset.Zero
                }

                // Reset the accumulator whenever the drag direction reverses so a
                // reversal reacts promptly instead of unwinding the whole run.
                accumulated = if ((dy < 0f) == (accumulated <= 0f)) accumulated + dy else dy

                when {
                    accumulated < -HEADER_SCROLL_THRESHOLD_PX -> onExpandedChange(false)
                    accumulated > HEADER_SCROLL_THRESHOLD_PX -> onExpandedChange(true)
                }
                return Offset.Zero // observe only; never consume the scroll
            }
        }
    }
}

// Scroll distance (px) a gesture must travel in one direction before the header
// collapses/expands. A dead-zone so brief or jittery scrolls don't toggle it.
private const val HEADER_SCROLL_THRESHOLD_PX = 90f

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

@Composable
private fun FilterHeader(
    greetingName: String,
    avatarInitial: String,
    isFetching: Boolean,
    statusFilter: TaskStatus?,
    priorityFilter: TaskPriority?,
    searchQuery: String,
    headerExpanded: Boolean,
    searchActive: Boolean,
    onSearchFocusChange: (Boolean) -> Unit,
    onStatusFilter: (TaskStatus?) -> Unit,
    onPriorityFilter: (TaskPriority?) -> Unit,
    onSearchQueryChange: (String) -> Unit,
) {
    // Greeting collapses whenever the header is collapsed OR the user is in
    // search mode (typing) — it's the least essential and frees the most space.
    val greetingVisible = headerExpanded && !searchActive
    // Search stays whenever the header is expanded, and is force-kept in search
    // mode so the field the user is typing in never slides out from under them.
    val searchVisible = headerExpanded || searchActive

    Surface(color = MaterialTheme.colorScheme.background) {
        Column(modifier = Modifier.fillMaxWidth()) {
            AnimatedVisibility(
                visible = greetingVisible,
                enter = expandVertically() + fadeIn(),
                exit = shrinkVertically() + fadeOut(),
            ) {
                // Voicely M1 greeting: "Salom, {name} 👋" + "Vazifalar" title +
                // trailing gradient monogram avatar.
                GreetingHeader(
                    name = greetingName,
                    initial = avatarInitial,
                    isFetching = isFetching,
                    modifier = Modifier.padding(horizontal = 22.dp, vertical = 8.dp),
                )
            }

            AnimatedVisibility(
                visible = searchVisible,
                enter = expandVertically() + fadeIn(),
                exit = shrinkVertically() + fadeOut(),
            ) {
                SearchField(
                    query = searchQuery,
                    onQueryChange = onSearchQueryChange,
                    onFocusChange = onSearchFocusChange,
                    modifier = Modifier.padding(horizontal = 22.dp, vertical = 6.dp),
                )
            }

            // Sticky filter row — always visible, on a solid background strip
            // with a bottom hairline so list rows scroll cleanly beneath it.
            Surface(
                color = MaterialTheme.colorScheme.background,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState())
                            .padding(horizontal = 22.dp, vertical = 10.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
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
                    }
                    // Bottom hairline appears only while the header is collapsed
                    // (filter row pinned) so it reads as an attached toolbar edge.
                    if (!greetingVisible) {
                        HorizontalDivider(
                            thickness = 1.dp,
                            color = MaterialTheme.colorScheme.outlineVariant,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun SearchField(
    query: String,
    onQueryChange: (String) -> Unit,
    onFocusChange: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
) {
    // Own the field text locally so every keystroke/delete is reflected
    // synchronously — the text field must never be driven by an async flow
    // round-trip (that lags and corrupts fast edits like held backspace). We
    // adopt [query] from the VM only when it diverges from what the user typed,
    // e.g. a programmatic clear, so external resets still work.
    var text by rememberSaveable { mutableStateOf(query) }
    LaunchedEffect(query) {
        if (query != text) text = query
    }

    OutlinedTextField(
        value = text,
        onValueChange = {
            text = it
            onQueryChange(it)
        },
        placeholder = { Text(stringResource(I18nR.string.tasks_list_search)) },
        singleLine = true,
        shape = scaledRadius(16.dp),
        leadingIcon = {
            Icon(
                imageVector = Icons.Outlined.Search,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        },
        modifier = modifier
            .fillMaxWidth()
            .heightIn(min = 50.dp)
            .onFocusChanged { onFocusChange(it.isFocused) },
    )
}

/**
 * Voicely M1 greeting row: a two-line greeting on the left, a 44dp gradient
 * monogram avatar on the right. While a background refresh is running a small
 * spinner sits just left of the avatar so refreshes stay visible.
 */
@Composable
private fun GreetingHeader(
    name: String,
    initial: String,
    isFetching: Boolean,
    modifier: Modifier = Modifier,
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = if (name.isBlank()) {
                    stringResource(I18nR.string.tasks_list_greeting_generic)
                } else {
                    stringResource(I18nR.string.tasks_list_greeting).replace("{name}", name)
                },
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                text = stringResource(I18nR.string.nav_tasks),
                style = MaterialTheme.typography.headlineSmall,
                color = MaterialTheme.colorScheme.onBackground,
            )
        }
        if (isFetching) {
            CircularProgressIndicator(
                strokeWidth = 2.dp,
                modifier = Modifier
                    .padding(end = 12.dp)
                    .size(16.dp),
            )
        }
        Box(
            modifier = Modifier
                .size(44.dp)
                .clip(CircleShape)
                .background(VoicelyBrush.avatar(initial.ifBlank { "AK" })),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = initial.ifBlank { "" },
                style = MaterialTheme.typography.titleSmall,
                color = Color.White,
                fontWeight = biasedWeight(FontWeight.Bold),
            )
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
            fontWeight = biasedWeight(FontWeight.Medium),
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
            // Bottom padding clears the floating tab bar (design M1 uses a 110px
            // bottom gutter) PLUS the system nav-bar inset, so the last card is
            // never hidden behind the bar. Horizontal 22dp aligns cards with the
            // header's 22dp gutter.
            val navBottom = WindowInsets.navigationBars
                .asPaddingValues()
                .calculateBottomPadding()
            LazyColumn(
                state = listState,
                contentPadding = PaddingValues(
                    start = 22.dp,
                    end = 22.dp,
                    top = 6.dp,
                    bottom = 120.dp + navBottom,
                ),
                verticalArrangement = Arrangement.spacedBy(14.dp),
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
    // Voicely task card: 20dp radius, flat (no drop shadow) with a hairline
    // border, and a 4dp priority stripe fused to the left edge (clipped to the
    // card corners). Elevation base is "0 · hairline" per the design system.
    val cardShape = scaledRadius(20.dp)
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = cardShape,
        shadowElevation = 0.dp,
        tonalElevation = 0.dp,
        border = customBorder(),
        modifier = Modifier
            .fillMaxWidth()
            .clip(cardShape)
            .clickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(IntrinsicSize.Min),
        ) {
            // 4dp priority stripe spanning the full card height; the parent
            // Surface clip (CardShape) rounds its top/bottom-left corners so the
            // stripe hugs the 20dp radius exactly like the design's border-left.
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .fillMaxHeight()
                    .background(priorityStripeColor(item.priority)),
            )
            Column(
                modifier = Modifier
                    .padding(16.dp)
                    .fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                // MCP M1 card order — top row: status pill (left) + BLOK/flag
                // chips (right); title; bottom row: avatar stack (left) +
                // deadline (right).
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
                    DirectionMarker(direction = item.direction)
                    Spacer(Modifier.weight(1f))
                    if (item.activeBlockerCount > 0) {
                        val sem = HokimiyatColors.semantic
                        Pill(
                            text = "⚠ ${item.activeBlockerCount}",
                            background = sem.dangerContainer,
                            foreground = sem.danger,
                        )
                    }
                    FlagChipRow(flags = item.flags)
                }

                Text(
                    text = item.title,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )

                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    AssigneeStack(item.assignees)
                    if (item.commentCount > 0) {
                        CommentBadge(
                            count = item.commentCount,
                            unread = hasUnreadComment,
                        )
                    }
                    Spacer(Modifier.weight(1f))
                    DeadlineLabel(deadline = item.deadline, isOverdue = item.isOverdue())
                }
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
        shape = scaledRadius(4.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
            fontWeight = biasedWeight(FontWeight.Bold),
        )
    }
}

@Composable
private fun DeadlineLabel(deadline: Instant?, isOverdue: Boolean) {
    val color = if (isOverdue) HokimiyatColors.semantic.danger
    else MaterialTheme.colorScheme.onSurfaceVariant
    val (text, unit) = formatDeadline(deadline)
    DeadlineLabel(
        text = if (isOverdue) "⚠ $text" else text,
        unit = unit,
        color = color,
        textStyle = MaterialTheme.typography.labelSmall,
        fontWeight = roleWeight(WeightRole.Times),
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
            fontWeight = biasedWeight(FontWeight.Medium),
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
                brush = VoicelyBrush.avatar(chip.userId.ifBlank { chip.initial }),
                foreground = Color.White,
                offsetIndex = index,
            )
        }
        val overflow = assignees.size - MAX_VISIBLE_ASSIGNEES
        if (overflow > 0) {
            AvatarBadge(
                initial = "+$overflow",
                // overflow chip uses the second Voicely avatar gradient so the
                // stack keeps a warm accent rather than a flat grey slug.
                brush = VoicelyBrush.avatar("overflow"),
                foreground = Color.White,
                offsetIndex = MAX_VISIBLE_ASSIGNEES,
            )
        }
    }
}

@Composable
private fun AvatarBadge(
    initial: String,
    brush: Brush,
    foreground: Color,
    offsetIndex: Int,
) {
    // 28dp gradient avatar with a 2dp card-surface ring; overlapping chips tuck
    // 9dp under the previous one, matching the design's avatar stack.
    Box(
        modifier = Modifier
            .offset(x = if (offsetIndex == 0) 0.dp else (-9 * offsetIndex).dp)
            .size(28.dp)
            .clip(CircleShape)
            .background(MaterialTheme.colorScheme.surface)
            .padding(2.dp)
            .clip(CircleShape)
            .background(brush),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = initial,
            style = MaterialTheme.typography.labelSmall,
            color = foreground,
            fontWeight = biasedWeight(FontWeight.Bold),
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
private fun formatDeadline(deadline: Instant?): Pair<String, DeadlineUnit> {
    if (deadline == null) {
        return stringResource(I18nR.string.common_dash) to DeadlineUnit.Date
    }
    val now = Instant.now()
    val diff = Duration.between(now, deadline)
    val absDays = kotlin.math.abs(diff.toDays())
    return when {
        absDays < 1 -> {
            val hours = kotlin.math.abs(diff.toHours()).toInt()
            pluralStringResource(I18nR.plurals.common_dur_hour, hours, hours) to DeadlineUnit.Hours
        }
        absDays < 7 -> {
            val days = diff.toDays().toInt()
            pluralStringResource(I18nR.plurals.common_dur_day, days, days) to DeadlineUnit.Days
        }
        else -> deadline.atZone(ZoneId.systemDefault()).format(DATE_FMT) to DeadlineUnit.Date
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
