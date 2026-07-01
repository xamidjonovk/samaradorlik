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
import androidx.compose.foundation.layout.imePadding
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
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.rememberModalBottomSheetState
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
import androidx.compose.ui.res.pluralStringResource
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
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.component.DeadlineLabel
import uz.hokimiyat.core.designsystem.component.DeadlineUnit
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.feature.kanban.domain.KANBAN_COLUMNS
import uz.hokimiyat.feature.kanban.domain.KanbanSort
import uz.hokimiyat.feature.kanban.domain.KanbanViewConfig
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskTransitionsUseCase
import uz.hokimiyat.feature.tasks.domain.TaskType
import uz.hokimiyat.feature.tasks.ui.list.priorityLabel
import uz.hokimiyat.feature.tasks.ui.list.priorityStripeColor
import uz.hokimiyat.feature.tasks.ui.list.FlagChipRow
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
    onSearchQueryChange: (String) -> Unit,
    onSortChange: (KanbanSort) -> Unit,
    onPriorityFilter: (TaskPriority?) -> Unit,
    onTypeFilter: (TaskType?) -> Unit,
    onToggleColumn: (TaskStatus) -> Unit,
    onClearFilters: () -> Unit,
    onApplyView: (String?) -> Unit,
    onSaveCurrentAsView: (String) -> Unit,
    onUpdateActiveView: () -> Unit,
    onDeleteView: (String) -> Unit,
    onDismissSaveError: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val columns = state.columns
    val pagerState = rememberPagerState(initialPage = 0) { columns.size.coerceAtLeast(1) }

    var draggingTaskId by remember { mutableStateOf<String?>(null) }
    var ghostX by remember { mutableFloatStateOf(0f) }
    var ghostY by remember { mutableFloatStateOf(0f) }
    var edgeDir by remember { mutableStateOf(0) }

    var viewsSheetOpen by remember { mutableStateOf(false) }
    var columnsSheetOpen by remember { mutableStateOf(false) }
    var saveSheetOpen by remember { mutableStateOf(false) }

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
        // projects-fp0v: imePadding shrinks usable area when the chip-row
        // search field's keyboard opens, so the active board column scrolls
        // up rather than being hidden behind the keyboard.
        BoxWithConstraints(modifier = Modifier.fillMaxSize().imePadding()) {
            val density = LocalDensity.current
            val containerMaxWidth = maxWidth
            val widthPx = with(density) { containerMaxWidth.toPx() }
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
                ViewBar(
                    config = state.viewConfig,
                    activeView = state.savedViews.firstOrNull { it.id == state.activeViewId },
                    isDirty = state.isDirty,
                    onOpenViews = { viewsSheetOpen = true },
                    onOpenSave = { saveSheetOpen = true },
                    onCycleSort = { onSortChange(nextSort(state.viewConfig.sort)) },
                )
                FilterChipsRow(
                    config = state.viewConfig,
                    onSearchQueryChange = onSearchQueryChange,
                    onCyclePriority = {
                        onPriorityFilter(nextInCycle(PRIORITY_CYCLE, state.viewConfig.filters.priority))
                    },
                    onCycleType = {
                        onTypeFilter(nextInCycle(TYPE_CYCLE, state.viewConfig.filters.type))
                    },
                    onClear = onClearFilters,
                )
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
                                .width(containerMaxWidth - 32.dp),
                        ) {
                            KanbanCardSurface(card = card, ghost = true)
                        }
                    }
                }
            }
        }
    }

    if (viewsSheetOpen) {
        ViewsSheet(
            views = state.savedViews,
            activeViewId = state.activeViewId,
            isDirty = state.isDirty,
            visibleColumnsCount = state.viewConfig.visibleColumns.size,
            onDismiss = { viewsSheetOpen = false },
            onApply = { id ->
                onApplyView(id)
                viewsSheetOpen = false
            },
            onDelete = onDeleteView,
            onUpdateActive = {
                onUpdateActiveView()
                viewsSheetOpen = false
            },
            onSaveCurrent = {
                viewsSheetOpen = false
                saveSheetOpen = true
            },
            onOpenColumns = {
                viewsSheetOpen = false
                columnsSheetOpen = true
            },
        )
    }

    if (columnsSheetOpen) {
        ColumnsSheet(
            visible = state.viewConfig.visibleColumns,
            onToggle = onToggleColumn,
            onDismiss = { columnsSheetOpen = false },
        )
    }

    if (saveSheetOpen) {
        // Close once VM publishes a new active view id — signals the create
        // succeeded. Errors stay surfaced inside the sheet so the user can
        // retry without losing their typed name.
        val activeIdAtOpen = remember { state.activeViewId }
        LaunchedEffect(state.activeViewId, state.savedViews.size) {
            if (state.activeViewId != activeIdAtOpen && state.saveError == null) {
                saveSheetOpen = false
            }
        }
        SaveViewSheet(
            saveError = state.saveError,
            onDismiss = {
                saveSheetOpen = false
                onDismissSaveError()
            },
            onSave = onSaveCurrentAsView,
        )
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
                    shape = scaledRadius(8.dp),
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
            fontWeight = biasedWeight(FontWeight.SemiBold),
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
        shape = scaledRadius(12.dp),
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
                    fontWeight = biasedWeight(FontWeight.SemiBold),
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
                FlagChipRow(flags = card.flags)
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
            fontWeight = biasedWeight(FontWeight.Medium),
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
        )
    }
}

@Composable
private fun DeadlineLabel(deadline: Instant?, status: TaskStatus) {
    val now = Instant.now()
    val overdue = deadline != null && status != TaskStatus.Completed && deadline.isBefore(now)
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
    val (text, unit) = formatDeadline(deadline)
    DeadlineLabel(
        text = prefix + text,
        unit = unit,
        color = color,
        textStyle = MaterialTheme.typography.labelSmall,
        fontWeight = biasedWeight(FontWeight.Medium),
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
            fontWeight = biasedWeight(FontWeight.Bold),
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
private const val COLUMN_GAP_DP = 12
private const val EDGE_ZONE_DP = 56
private const val EDGE_INTERVAL_MS = 650L
private const val MOVE_ERROR_TIMEOUT_MS = 2_400L

private val SORT_CYCLE: List<KanbanSort> = listOf(
    KanbanSort.Priority,
    KanbanSort.Deadline,
    KanbanSort.CreatedAt,
)

private val PRIORITY_CYCLE: List<TaskPriority?> = listOf(
    null,
    TaskPriority.High,
    TaskPriority.Medium,
    TaskPriority.Low,
)

private val TYPE_CYCLE: List<TaskType?> = listOf(
    null,
    TaskType.Simple,
    TaskType.Linked,
    TaskType.Urgent,
    TaskType.Recurring,
    TaskType.Team,
)

private fun nextSort(current: KanbanSort): KanbanSort = nextInCycle(SORT_CYCLE, current)

private fun <T> nextInCycle(cycle: List<T>, current: T): T {
    val idx = cycle.indexOf(current).let { if (it < 0) -1 else it }
    return cycle[(idx + 1) % cycle.size]
}

@Composable
@androidx.compose.runtime.ReadOnlyComposable
private fun sortLabel(sort: KanbanSort): String = stringResource(
    when (sort) {
        KanbanSort.Priority -> I18nR.string.kanban_sort_priority
        KanbanSort.Deadline -> I18nR.string.kanban_sort_deadline
        KanbanSort.CreatedAt -> I18nR.string.kanban_sort_created
    },
)

@Composable
@androidx.compose.runtime.ReadOnlyComposable
private fun priorityChipLabel(priority: TaskPriority?): String =
    priority?.let { priorityLabel(it) } ?: stringResource(I18nR.string.kanban_priority_all)

@Composable
@androidx.compose.runtime.ReadOnlyComposable
private fun typeChipLabel(type: TaskType?): String = stringResource(
    when (type) {
        null -> I18nR.string.kanban_type_all
        TaskType.Simple -> I18nR.string.kanban_type_simple
        TaskType.Linked -> I18nR.string.kanban_type_linked
        TaskType.Urgent -> I18nR.string.kanban_type_urgent
        TaskType.Recurring -> I18nR.string.kanban_type_recurring
        TaskType.Team -> I18nR.string.kanban_type_team
    },
)

@Composable
private fun ViewBar(
    config: KanbanViewConfig,
    activeView: KanbanSavedView?,
    isDirty: Boolean,
    onOpenViews: () -> Unit,
    onOpenSave: () -> Unit,
    onCycleSort: () -> Unit,
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            ViewBarChip(
                text = (activeView?.name ?: stringResource(I18nR.string.kanban_saved_views_default))
                    .let { if (isDirty) "$it *" else it },
                onClick = onOpenViews,
                emphasized = activeView != null,
            )
            ViewBarChip(
                text = "↕ ${sortLabel(config.sort)}",
                onClick = onCycleSort,
            )
            Spacer(Modifier.weight(1f))
            ViewBarChip(
                text = stringResource(I18nR.string.kanban_save),
                onClick = onOpenSave,
                accent = true,
            )
        }
    }
}

@Composable
private fun ViewBarChip(
    text: String,
    onClick: () -> Unit,
    emphasized: Boolean = false,
    accent: Boolean = false,
) {
    val bg = when {
        accent -> MaterialTheme.colorScheme.primaryContainer
        emphasized -> MaterialTheme.colorScheme.secondaryContainer
        else -> MaterialTheme.colorScheme.surfaceVariant
    }
    val fg = when {
        accent -> MaterialTheme.colorScheme.onPrimaryContainer
        emphasized -> MaterialTheme.colorScheme.onSecondaryContainer
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Surface(
        color = bg,
        contentColor = fg,
        shape = RoundedCornerShape(50),
        modifier = Modifier.clickable(onClick = onClick),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun FilterChipsRow(
    config: KanbanViewConfig,
    onSearchQueryChange: (String) -> Unit,
    onCyclePriority: () -> Unit,
    onCycleType: () -> Unit,
    onClear: () -> Unit,
) {
    val sem = HokimiyatColors.semantic
    val filtersActive = config.filters.priority != null ||
        config.filters.type != null ||
        config.filters.search.isNotEmpty()
    Surface(
        color = MaterialTheme.colorScheme.surface,
        tonalElevation = 1.dp,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            OutlinedTextField(
                value = config.filters.search,
                onValueChange = onSearchQueryChange,
                placeholder = { Text(stringResource(I18nR.string.kanban_search)) },
                singleLine = true,
                shape = scaledRadius(20.dp),
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 40.dp),
            )
            ViewBarChip(
                text = priorityChipLabel(config.filters.priority),
                onClick = onCyclePriority,
                emphasized = config.filters.priority != null,
            )
            ViewBarChip(
                text = typeChipLabel(config.filters.type),
                onClick = onCycleType,
                emphasized = config.filters.type != null,
            )
            if (filtersActive) {
                Surface(
                    color = sem.dangerContainer,
                    contentColor = sem.danger,
                    shape = RoundedCornerShape(50),
                    modifier = Modifier.clickable(onClick = onClear),
                ) {
                    Text(
                        text = "×",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = biasedWeight(FontWeight.Bold),
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ViewsSheet(
    views: List<KanbanSavedView>,
    activeViewId: String?,
    isDirty: Boolean,
    visibleColumnsCount: Int,
    onDismiss: () -> Unit,
    onApply: (String?) -> Unit,
    onDelete: (String) -> Unit,
    onUpdateActive: () -> Unit,
    onSaveCurrent: () -> Unit,
    onOpenColumns: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = stringResource(I18nR.string.kanban_saved_views),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )

            // Default — clears active view + resets config.
            SavedViewRow(
                name = stringResource(I18nR.string.kanban_saved_views_default),
                checked = activeViewId == null,
                onApply = { onApply(null) },
                onDelete = null,
            )

            views.forEach { view ->
                SavedViewRow(
                    name = view.name,
                    checked = view.id == activeViewId,
                    onApply = { onApply(view.id) },
                    onDelete = { onDelete(view.id) },
                )
            }

            if (activeViewId != null && isDirty) {
                Button(
                    onClick = onUpdateActive,
                    modifier = Modifier.fillMaxWidth(),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = HokimiyatColors.semantic.success,
                        contentColor = MaterialTheme.colorScheme.surface,
                    ),
                ) {
                    Text(
                        text = stringResource(I18nR.string.kanban_update_view)
                            .replace(
                                "{name}",
                                views.firstOrNull { it.id == activeViewId }?.name.orEmpty(),
                            ),
                    )
                }
            }
            Button(
                onClick = onSaveCurrent,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(text = stringResource(I18nR.string.kanban_save_current))
            }
            TextButton(
                onClick = onOpenColumns,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    text = stringResource(I18nR.string.kanban_columns) +
                        " ($visibleColumnsCount)",
                )
            }
        }
    }
}

@Composable
private fun SavedViewRow(
    name: String,
    checked: Boolean,
    onApply: () -> Unit,
    onDelete: (() -> Unit)?,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onApply)
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            text = name,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(1f),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        if (checked) {
            Text(
                text = "✓",
                style = MaterialTheme.typography.titleSmall,
                color = HokimiyatColors.semantic.success,
            )
        }
        if (onDelete != null) {
            TextButton(onClick = onDelete) {
                Text(
                    text = stringResource(I18nR.string.kanban_delete_view),
                    color = HokimiyatColors.semantic.danger,
                    style = MaterialTheme.typography.labelMedium,
                )
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ColumnsSheet(
    visible: List<TaskStatus>,
    onToggle: (TaskStatus) -> Unit,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(
                text = stringResource(I18nR.string.kanban_columns),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
            KANBAN_COLUMNS.forEach { status ->
                val checked = status in visible
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { onToggle(status) }
                        .padding(vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(20.dp)
                            .clip(scaledRadius(4.dp))
                            .background(
                                if (checked) MaterialTheme.colorScheme.primary
                                else MaterialTheme.colorScheme.surfaceVariant,
                            ),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (checked) {
                            Text(
                                text = "✓",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onPrimary,
                                fontWeight = biasedWeight(FontWeight.Bold),
                            )
                        }
                    }
                    Text(
                        text = statusLabel(status),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SaveViewSheet(
    saveError: KanbanSaveError?,
    onDismiss: () -> Unit,
    onSave: (String) -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var name by remember { mutableStateOf("") }
    val sem = HokimiyatColors.semantic
    val duplicateMsg = stringResource(I18nR.string.kanban_save_duplicate)
    val genericMsg = stringResource(I18nR.string.kanban_save_error)
    val errorText = when (saveError) {
        KanbanSaveError.Duplicate -> duplicateMsg
        is KanbanSaveError.Other -> saveError.cause.userMessage() ?: genericMsg
        null -> null
    }
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
    ) {
        // projects-fp0v: imePadding lets the sheet rise above the keyboard
        // when the name field is focused, so the Save button stays tappable.
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .imePadding()
                .padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = stringResource(I18nR.string.kanban_save_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
            Text(
                text = stringResource(I18nR.string.kanban_save_name),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            OutlinedTextField(
                value = name,
                onValueChange = { name = it },
                placeholder = {
                    Text(stringResource(I18nR.string.kanban_save_name_placeholder))
                },
                singleLine = true,
                shape = scaledRadius(12.dp),
                modifier = Modifier.fillMaxWidth(),
            )
            if (errorText != null) {
                Text(
                    text = errorText,
                    style = MaterialTheme.typography.bodySmall,
                    color = sem.danger,
                )
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                TextButton(
                    onClick = onDismiss,
                    modifier = Modifier.weight(1f),
                ) {
                    Text(stringResource(I18nR.string.kanban_cancel))
                }
                Button(
                    onClick = { onSave(name) },
                    enabled = name.trim().isNotEmpty(),
                    modifier = Modifier.weight(1f),
                ) {
                    Text(stringResource(I18nR.string.kanban_save))
                }
            }
        }
    }
}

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
                                flags = emptyList(),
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
                                flags = listOf(TaskFlag.Blocked),
                                assignees = (1..5).map {
                                    KanbanAssigneeChip("u$it", "X")
                                },
                            ),
                        ),
                    ),
                    KanbanColumn(status = TaskStatus.InReview, cards = emptyList()),
                    KanbanColumn(status = TaskStatus.Completed, cards = emptyList()),
                ),
            ),
            onRefresh = {},
            onCardDropped = { _, _ -> },
            onTaskClick = {},
            onDismissMoveError = {},
            onSearchQueryChange = {},
            onSortChange = {},
            onPriorityFilter = {},
            onTypeFilter = {},
            onToggleColumn = {},
            onClearFilters = {},
            onApplyView = {},
            onSaveCurrentAsView = {},
            onUpdateActiveView = {},
            onDeleteView = {},
            onDismissSaveError = {},
        )
    }
}
