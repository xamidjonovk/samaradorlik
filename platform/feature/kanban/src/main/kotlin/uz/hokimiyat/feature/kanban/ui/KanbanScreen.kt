package uz.hokimiyat.feature.kanban.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.PagerState
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Inbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskTransitionsUseCase
import uz.hokimiyat.feature.tasks.domain.TaskType
import uz.hokimiyat.feature.tasks.ui.list.priorityLabel
import uz.hokimiyat.feature.tasks.ui.list.priorityStripeColor
import uz.hokimiyat.feature.tasks.ui.list.statusLabel
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless kanban board. Mirrors `mobile/app/kanban.tsx`'s P5.2 surface:
 * a HorizontalPager-snapped column carousel with a sticky tab strip on top.
 * Long-press on a card primes drag — the ghost follows the finger; when the
 * finger lingers within [EDGE_ZONE_DP] of either edge the pager auto-pages
 * every [EDGE_INTERVAL_MS]; releasing fires [onCardDropped] with the page's
 * status. Saved views + filter chips bar are P5.3.
 */
@OptIn(ExperimentalFoundationApi::class, ExperimentalMaterial3Api::class)
@Composable
fun KanbanScreen(
    state: KanbanUiState,
    onRefresh: () -> Unit,
    onCardDropped: (taskId: String, target: TaskStatus) -> Unit,
    onTaskClick: (String) -> Unit,
    onDismissMoveError: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val columns = state.columns
    val pagerState = rememberPagerState(initialPage = 0) { columns.size.coerceAtLeast(1) }

    var draggingTaskId by remember { mutableStateOf<String?>(null) }
    var ghostX by remember { mutableFloatStateOf(0f) }
    var ghostY by remember { mutableFloatStateOf(0f) }
    var edgeDir by remember { mutableStateOf(0) }

    val draggingCard by remember(state.columns) {
        derivedStateOf {
            val id = draggingTaskId ?: return@derivedStateOf null
            state.columns.asSequence().flatMap { it.cards.asSequence() }.firstOrNull { it.id == id }
        }
    }

    val transitions = remember { TaskTransitionsUseCase() }
    val targetStatus = columns.getOrNull(pagerState.currentPage)?.status
    val dragging = draggingCard
    val dropOk = dragging != null && targetStatus != null &&
        targetStatus != dragging.status &&
        transitions.canTransition(dragging.status, targetStatus) &&
        !transitions.needsReason(dragging.status, targetStatus)
    val dropBad = dragging != null && targetStatus != null &&
        targetStatus != dragging.status && !dropOk

    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
            val density = LocalDensity.current
            val widthPx = with(density) { maxWidth.toPx() }
            val edgeZonePx = with(density) { EDGE_ZONE_DP.dp.toPx() }

            // Auto-page while finger lingers near an edge during a drag.
            LaunchedEffect(draggingTaskId, edgeDir, columns.size) {
                if (draggingTaskId == null || edgeDir == 0 || columns.size <= 1) return@LaunchedEffect
                while (true) {
                    delay(EDGE_INTERVAL_MS)
                    val next = (pagerState.currentPage + edgeDir).coerceIn(0, columns.lastIndex)
                    if (next == pagerState.currentPage) break
                    pagerState.animateScrollToPage(next)
                }
            }

            // Soft toast: clear move error after a short window.
            LaunchedEffect(state.moveError) {
                if (state.moveError == null) return@LaunchedEffect
                delay(MOVE_ERROR_TIMEOUT_MS)
                onDismissMoveError()
            }

            // Reset edge state when drag ends.
            LaunchedEffect(draggingTaskId) {
                if (draggingTaskId == null) edgeDir = 0
            }

            // Resync pager when column count shrinks (filters / saved views).
            LaunchedEffect(columns.size) {
                snapshotFlow { pagerState.currentPage }.collectLatest { idx ->
                    if (columns.isNotEmpty() && idx >= columns.size) {
                        pagerState.scrollToPage(columns.lastIndex)
                    }
                }
            }

            Column(modifier = Modifier.fillMaxSize()) {
                ColumnTabs(
                    columns = columns,
                    pagerState = pagerState,
                    isDragging = draggingTaskId != null,
                    dropOk = dropOk,
                    dropBad = dropBad,
                )

                val moveError = state.moveError
                if (moveError != null) {
                    val invalidMsg = stringResource(I18nR.string.kanban_move_invalid)
                    val fallbackMsg = stringResource(I18nR.string.kanban_move_error)
                    val msg = when (moveError) {
                        KanbanMoveError.IllegalTransition -> invalidMsg
                        is KanbanMoveError.Server -> moveError.cause.userMessage() ?: fallbackMsg
                    }
                    MoveErrorBanner(message = msg, onDismiss = onDismissMoveError)
                }

                Box(modifier = Modifier.fillMaxSize()) {
                    when {
                        state.isLoading && columns.all { it.cards.isEmpty() } -> {
                            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                                CircularProgressIndicator()
                            }
                        }
                        columns.isEmpty() -> {
                            EmptyState()
                        }
                        else -> {
                            HorizontalPager(
                                state = pagerState,
                                userScrollEnabled = draggingTaskId == null,
                                contentPadding = PaddingValues(horizontal = 16.dp),
                                pageSpacing = COLUMN_GAP_DP.dp,
                                modifier = Modifier.fillMaxSize(),
                            ) { pageIndex ->
                                val column = columns[pageIndex]
                                ColumnContent(
                                    column = column,
                                    isRefreshing = state.isRefreshing,
                                    onRefresh = onRefresh,
                                    draggingId = draggingTaskId,
                                    onTaskClick = onTaskClick,
                                    onCardLongPressDragStart = { taskId, windowPos ->
                                        draggingTaskId = taskId
                                        ghostX = windowPos.x
                                        ghostY = windowPos.y
                                    },
                                    onDrag = { drag ->
                                        ghostX += drag.x
                                        ghostY += drag.y
                                        edgeDir = when {
                                            ghostX > widthPx - edgeZonePx -> 1
                                            ghostX < edgeZonePx -> -1
                                            else -> 0
                                        }
                                    },
                                    onDragEnd = { taskId ->
                                        val tgt = columns.getOrNull(pagerState.currentPage)?.status
                                        if (tgt != null) onCardDropped(taskId, tgt)
                                        draggingTaskId = null
                                        edgeDir = 0
                                    },
                                    onDragCancel = {
                                        draggingTaskId = null
                                        edgeDir = 0
                                    },
                                )
                            }
                        }
                    }

                    // Floating drag ghost — half-card-width offset centers it
                    // under the finger, with a -40dp lift so the title clears
                    // the touch point.
                    val card = dragging
                    if (card != null) {
                        val ghostWidthPx = widthPx - with(density) { 32.dp.toPx() }
                        val liftPx = with(density) { 40.dp.toPx() }
                        Box(
                            modifier = Modifier
                                .offset {
                                    IntOffset(
                                        x = (ghostX - ghostWidthPx / 2f).toInt(),
                                        y = (ghostY - liftPx).toInt(),
                                    )
                                }
                                .width(maxWidth - 32.dp),
                        ) {
                            KanbanCardSurface(card = card, ghost = true)
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun ColumnTabs(
    columns: List<KanbanColumn>,
    pagerState: PagerState,
    isDragging: Boolean,
    dropOk: Boolean,
    dropBad: Boolean,
) {
    val scope = rememberCoroutineScope()
    Surface(
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            columns.forEachIndexed { index, column ->
                val active = index == pagerState.currentPage
                val isTarget = isDragging && active
                val sem = HokimiyatColors.semantic
                val bg = when {
                    isTarget && dropOk -> sem.success
                    isTarget && dropBad -> sem.danger
                    active -> MaterialTheme.colorScheme.onSurface
                    else -> Color.Transparent
                }
                val fg = if (active || isTarget) MaterialTheme.colorScheme.surface
                else MaterialTheme.colorScheme.onSurfaceVariant
                Surface(
                    color = bg,
                    contentColor = fg,
                    shape = RoundedCornerShape(8.dp),
                    modifier = Modifier
                        .weight(1f)
                        .clickable {
                            scope.launch { pagerState.animateScrollToPage(index) }
                        },
                ) {
                    TabContent(
                        status = column.status,
                        count = column.cards.size,
                        active = active || isTarget,
                    )
                }
            }
        }
    }
}

@Composable
private fun TabContent(status: TaskStatus, count: Int, active: Boolean) {
    Column(
        modifier = Modifier.padding(horizontal = 6.dp, vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            text = statusLabel(status),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = count.toString(),
            style = MaterialTheme.typography.labelSmall,
            color = if (active) MaterialTheme.colorScheme.surface.copy(alpha = 0.8f)
            else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.7f),
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ColumnContent(
    column: KanbanColumn,
    isRefreshing: Boolean,
    onRefresh: () -> Unit,
    draggingId: String?,
    onTaskClick: (String) -> Unit,
    onCardLongPressDragStart: (taskId: String, windowPos: Offset) -> Unit,
    onDrag: (Offset) -> Unit,
    onDragEnd: (taskId: String) -> Unit,
    onDragCancel: () -> Unit,
) {
    PullToRefreshBox(
        isRefreshing = isRefreshing,
        onRefresh = onRefresh,
        modifier = Modifier.fillMaxSize(),
    ) {
        if (column.cards.isEmpty()) {
            ColumnEmpty()
        } else {
            LazyColumn(
                contentPadding = PaddingValues(vertical = 12.dp, horizontal = 4.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                items(column.cards, key = { it.id }) { card ->
                    DraggableCard(
                        card = card,
                        isBeingDragged = card.id == draggingId,
                        onClick = { onTaskClick(card.id) },
                        onLongPressDragStart = { windowPos ->
                            onCardLongPressDragStart(card.id, windowPos)
                        },
                        onDrag = onDrag,
                        onDragEnd = { onDragEnd(card.id) },
                        onDragCancel = onDragCancel,
                    )
                }
            }
        }
    }
}

@Composable
private fun DraggableCard(
    card: KanbanUiCard,
    isBeingDragged: Boolean,
    onClick: () -> Unit,
    onLongPressDragStart: (windowPos: Offset) -> Unit,
    onDrag: (Offset) -> Unit,
    onDragEnd: () -> Unit,
    onDragCancel: () -> Unit,
) {
    var cardWindowPos by remember { mutableStateOf(Offset.Zero) }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .alpha(if (isBeingDragged) 0.3f else 1f)
            .onGloballyPositioned { cardWindowPos = it.positionInWindow() }
            .pointerInput(card.id) {
                detectDragGesturesAfterLongPress(
                    onDragStart = { local ->
                        onLongPressDragStart(cardWindowPos + local)
                    },
                    onDrag = { change, dragAmount ->
                        change.consume()
                        onDrag(dragAmount)
                    },
                    onDragEnd = onDragEnd,
                    onDragCancel = onDragCancel,
                )
            }
            .clickable(onClick = onClick),
    ) {
        KanbanCardSurface(card = card, ghost = false)
    }
}

@Composable
private fun KanbanCardSurface(card: KanbanUiCard, ghost: Boolean) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(
            width = if (ghost) 2.dp else 1.dp,
            color = if (ghost) MaterialTheme.colorScheme.primary
            else MaterialTheme.colorScheme.outlineVariant,
        ),
        tonalElevation = if (ghost) 8.dp else 0.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row {
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .heightIn(min = 60.dp)
                    .background(priorityStripeColor(card.priority)),
            )
            Column(
                modifier = Modifier
                    .padding(12.dp)
                    .fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = card.title,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Pill(
                        text = priorityLabel(card.priority),
                        background = MaterialTheme.colorScheme.surfaceVariant,
                        foreground = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    if (card.type == TaskType.Urgent) {
                        val sem = HokimiyatColors.semantic
                        Pill(
                            text = "⚡ " + stringResource(I18nR.string.kanban_urgent),
                            background = sem.dangerContainer,
                            foreground = sem.danger,
                        )
                    }
                    if (card.activeBlockerCount > 0) {
                        val sem = HokimiyatColors.semantic
                        Pill(
                            text = "⚠ ${card.activeBlockerCount}",
                            background = sem.dangerContainer,
                            foreground = sem.danger,
                        )
                    }
                    Spacer(Modifier.weight(1f))
                    DeadlineLabel(deadline = card.deadline, status = card.status)
                }
                if (card.assignees.isNotEmpty()) {
                    AssigneeStack(card.assignees)
                }
            }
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
private fun DeadlineLabel(deadline: Instant?, status: TaskStatus) {
    val now = Instant.now()
    val overdue = deadline != null && status != TaskStatus.Done && deadline.isBefore(now)
    val soon = deadline != null && !overdue &&
        Duration.between(now, deadline).toHours() < 24
    val sem = HokimiyatColors.semantic
    val color = when {
        overdue -> sem.danger
        soon -> sem.warning
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    val prefix = when {
        overdue -> "⚠ "
        soon -> "⏰ "
        else -> ""
    }
    Text(
        text = prefix + formatDeadline(deadline),
        style = MaterialTheme.typography.labelSmall,
        color = color,
        fontWeight = FontWeight.Medium,
    )
}

@Composable
private fun AssigneeStack(assignees: List<KanbanAssigneeChip>) {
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
private fun ColumnEmpty() {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .padding(top = 48.dp),
        contentAlignment = Alignment.TopCenter,
    ) {
        Text(
            text = stringResource(I18nR.string.kanban_empty),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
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
            text = stringResource(I18nR.string.kanban_empty),
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            text = stringResource(I18nR.string.kanban_drag_hint),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun MoveErrorBanner(message: String, onDismiss: () -> Unit) {
    val sem = HokimiyatColors.semantic
    Surface(
        color = sem.dangerContainer,
        contentColor = sem.danger,
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onDismiss),
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
        )
    }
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
private const val COLUMN_GAP_DP = 12
private const val EDGE_ZONE_DP = 56
private const val EDGE_INTERVAL_MS = 650L
private const val MOVE_ERROR_TIMEOUT_MS = 2_400L

@Preview(showBackground = true)
@Composable
private fun KanbanScreenPopulatedPreview() {
    HokimiyatTheme {
        KanbanScreen(
            state = KanbanUiState(
                isLoading = false,
                columns = listOf(
                    KanbanColumn(
                        status = TaskStatus.Assigned,
                        cards = listOf(
                            KanbanUiCard(
                                id = "1",
                                title = "Sentyabr oyiga hisobot tayyorlash",
                                status = TaskStatus.Assigned,
                                priority = TaskPriority.High,
                                type = TaskType.Simple,
                                deadline = Instant.now().plus(Duration.ofHours(6)),
                                activeBlockerCount = 0,
                                assignees = listOf(
                                    KanbanAssigneeChip("u1", "A"),
                                    KanbanAssigneeChip("u2", "B"),
                                ),
                            ),
                        ),
                    ),
                    KanbanColumn(
                        status = TaskStatus.InProgress,
                        cards = listOf(
                            KanbanUiCard(
                                id = "2",
                                title = "Bo'lim ish rejasi",
                                status = TaskStatus.InProgress,
                                priority = TaskPriority.Medium,
                                type = TaskType.Urgent,
                                deadline = Instant.now().minus(Duration.ofHours(3)),
                                activeBlockerCount = 1,
                                assignees = (1..5).map {
                                    KanbanAssigneeChip("u$it", "X")
                                },
                            ),
                        ),
                    ),
                    KanbanColumn(status = TaskStatus.Blocker, cards = emptyList()),
                    KanbanColumn(status = TaskStatus.Review, cards = emptyList()),
                    KanbanColumn(status = TaskStatus.Done, cards = emptyList()),
                ),
            ),
            onRefresh = {},
            onCardDropped = { _, _ -> },
            onTaskClick = {},
            onDismissMoveError = {},
        )
    }
}
