package uz.hokimiyat.feature.calendar.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowRight
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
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
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.TextStyle
import java.util.Locale
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.feature.calendar.domain.BusinessCalendar
import uz.hokimiyat.feature.calendar.domain.Holiday
import uz.hokimiyat.feature.calendar.domain.HolidayIndex
import uz.hokimiyat.feature.calendar.domain.WorkConfig
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.ui.list.statusLabel
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless calendar. Mirrors `mobile/app/calendar.tsx` scope reduced to the
 * P7.2 cut: 7-column month grid with weekday header, work-day vs holiday
 * shading, today marker, deadline-count badge per cell. The selected day's
 * tasks render inline below the grid (no modal sheet) — tapping a day swaps
 * the panel content. When no day is selected, panel falls back to today.
 */
@Composable
fun CalendarScreen(
    state: CalendarUiState,
    onPrevMonth: () -> Unit,
    onNextMonth: () -> Unit,
    onSelectDay: (LocalDate) -> Unit,
    onTaskClick: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val business = remember { BusinessCalendar() }
    val today = remember(state.zone) { LocalDate.now(state.zone) }
    val panelDate = state.selectedDate ?: today
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            MonthHeader(
                anchor = state.monthAnchor,
                onPrev = onPrevMonth,
                onNext = onNextMonth,
            )
            WeekdayStrip()
            if (state.error != null && state.tasksByDay.isEmpty() && !state.isLoading) {
                val fallback = stringResource(I18nR.string.common_unexpected_error)
                ErrorBanner(message = state.error.userMessage() ?: fallback)
            }
            if (state.isLoading) {
                Box(modifier = Modifier.weight(1f)) {
                    CircularProgressIndicator(modifier = Modifier.align(Alignment.Center))
                }
            } else {
                MonthGrid(
                    anchor = state.monthAnchor,
                    today = today,
                    selectedDate = state.selectedDate,
                    workConfig = state.workConfig,
                    holidayIndex = state.holidayIndex,
                    tasksByDay = state.tasksByDay,
                    business = business,
                    onSelectDay = onSelectDay,
                )
                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                SelectedDayPanel(
                    date = panelDate,
                    holiday = business.holidayFor(panelDate, state.holidayIndex),
                    tasks = state.tasksByDay[panelDate].orEmpty(),
                    zone = state.zone,
                    onTaskClick = onTaskClick,
                    modifier = Modifier.weight(1f),
                )
            }
        }
    }
}

@Composable
private fun MonthHeader(
    anchor: YearMonth,
    onPrev: () -> Unit,
    onNext: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 8.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconButton(onClick = onPrev) {
            Icon(
                imageVector = Icons.AutoMirrored.Outlined.KeyboardArrowLeft,
                contentDescription = null,
            )
        }
        Text(
            text = anchor.format(MONTH_TITLE_FMT),
            style = MaterialTheme.typography.titleMedium,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            modifier = Modifier.weight(1f),
            textAlign = TextAlign.Center,
        )
        IconButton(onClick = onNext) {
            Icon(
                imageVector = Icons.AutoMirrored.Outlined.KeyboardArrowRight,
                contentDescription = null,
            )
        }
    }
}

@Composable
private fun WeekdayStrip() {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 8.dp, vertical = 4.dp),
    ) {
        WEEK_ORDER.forEach { dow ->
            Text(
                text = dow.getDisplayName(TextStyle.SHORT, Locale.getDefault()),
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
                fontWeight = biasedWeight(FontWeight.Medium),
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@Composable
private fun MonthGrid(
    anchor: YearMonth,
    today: LocalDate,
    selectedDate: LocalDate?,
    workConfig: WorkConfig,
    holidayIndex: HolidayIndex,
    tasksByDay: Map<LocalDate, List<CalendarTaskRow>>,
    business: BusinessCalendar,
    onSelectDay: (LocalDate) -> Unit,
) {
    // Mon-first grid: leading offset = 0 for Mon … 6 for Sun. Rolling all
    // weekday math through ISO `value` keeps backendDay (Mon=0) consistent.
    val firstOffset = anchor.atDay(1).dayOfWeek.value - 1
    val daysInMonth = anchor.lengthOfMonth()
    val totalCells = firstOffset + daysInMonth
    val trailing = (7 - totalCells % 7) % 7
    val rows: List<List<LocalDate?>> = remember(anchor) {
        buildList {
            repeat(firstOffset) { add(null) }
            for (i in 1..daysInMonth) add(anchor.atDay(i))
            repeat(trailing) { add(null) }
        }.chunked(7)
    }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 8.dp, vertical = 4.dp),
    ) {
        rows.forEach { row ->
            Row(modifier = Modifier.fillMaxWidth()) {
                row.forEach { date ->
                    if (date == null) {
                        Spacer(
                            modifier = Modifier
                                .weight(1f)
                                .aspectRatio(1f),
                        )
                    } else {
                        Box(modifier = Modifier.weight(1f)) {
                            DayCell(
                                date = date,
                                isToday = date == today,
                                isSelected = date == selectedDate,
                                isWorkDay = business.isWorkDay(date, workConfig, holidayIndex),
                                isHoliday = business.holidayFor(date, holidayIndex) != null,
                                tasks = tasksByDay[date].orEmpty(),
                                onClick = { onSelectDay(date) },
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun DayCell(
    date: LocalDate,
    isToday: Boolean,
    isSelected: Boolean,
    isWorkDay: Boolean,
    isHoliday: Boolean,
    tasks: List<CalendarTaskRow>,
    onClick: () -> Unit,
) {
    val sem = HokimiyatColors.semantic
    val bg = when {
        isSelected -> MaterialTheme.colorScheme.primary
        isHoliday -> HOLIDAY_BG
        !isWorkDay -> RESTDAY_BG
        else -> Color.Transparent
    }
    val fg = when {
        isSelected -> MaterialTheme.colorScheme.onPrimary
        isHoliday -> HOLIDAY_FG
        !isWorkDay -> RESTDAY_FG
        isToday -> MaterialTheme.colorScheme.primary
        else -> MaterialTheme.colorScheme.onSurface
    }
    val border = if (isToday && !isSelected) {
        BorderStroke(1.dp, MaterialTheme.colorScheme.primary)
    } else null
    val nowMs = System.currentTimeMillis()
    val hasOverdue = tasks.any { row ->
        row.status != TaskStatus.Completed &&
            row.status != TaskStatus.Archived &&
            row.deadline.toEpochMilli() < nowMs
    }
    val badgeBg = when {
        isSelected -> Color.White.copy(alpha = 0.25f)
        hasOverdue -> sem.dangerContainer
        isToday -> sem.warningContainer
        else -> MaterialTheme.colorScheme.surfaceVariant
    }
    val badgeFg = when {
        isSelected -> Color.White
        hasOverdue -> sem.danger
        isToday -> sem.warning
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Box(
        modifier = Modifier
            .aspectRatio(1f)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            Surface(
                color = bg,
                contentColor = fg,
                shape = scaledRadius(10.dp),
                border = border,
                modifier = Modifier.size(34.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text(
                        text = date.dayOfMonth.toString(),
                        style = MaterialTheme.typography.bodyMedium,
                        fontWeight = if (isToday || isSelected || isHoliday || !isWorkDay) {
                            FontWeight.SemiBold
                        } else {
                            FontWeight.Normal
                        },
                    )
                }
            }
            Spacer(Modifier.height(2.dp))
            if (tasks.isNotEmpty()) {
                Surface(
                    color = badgeBg,
                    contentColor = badgeFg,
                    shape = RoundedCornerShape(50),
                ) {
                    Text(
                        text = if (tasks.size > 99) "99+" else tasks.size.toString(),
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp),
                    )
                }
            } else {
                Spacer(Modifier.height(14.dp))
            }
        }
    }
}

@Composable
private fun SelectedDayPanel(
    date: LocalDate,
    holiday: Holiday?,
    tasks: List<CalendarTaskRow>,
    zone: ZoneId,
    onTaskClick: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            text = date.format(SHEET_TITLE_FMT),
            style = MaterialTheme.typography.titleMedium,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            modifier = Modifier.padding(top = 12.dp),
        )
        if (holiday != null) {
            Surface(
                color = HOLIDAY_BG,
                contentColor = HOLIDAY_FG,
                shape = scaledRadius(10.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    text = holiday.name,
                    style = MaterialTheme.typography.bodySmall,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                )
            }
        }
        if (tasks.isEmpty()) {
            Text(
                text = stringResource(I18nR.string.calendar_no_tasks),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 24.dp),
                textAlign = TextAlign.Center,
            )
        } else {
            // Bottom padding clears the floating tab bar (120dp gutter, matching
            // the task list) PLUS the system nav-bar inset, so the last task row
            // is never hidden behind the bar.
            val navBottom = WindowInsets.navigationBars
                .asPaddingValues()
                .calculateBottomPadding()
            LazyColumn(
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(bottom = 120.dp + navBottom),
            ) {
                items(tasks, key = CalendarTaskRow::id) { row ->
                    DayTaskRow(row = row, zone = zone, onClick = { onTaskClick(row.id) })
                }
            }
        }
    }
}

@Composable
private fun DayTaskRow(
    row: CalendarTaskRow,
    zone: ZoneId,
    onClick: () -> Unit,
) {
    val isOverdue = row.status != TaskStatus.Completed &&
        row.status != TaskStatus.Archived &&
        row.deadline.isBefore(Instant.now())
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
    ) {
        Row(modifier = Modifier.fillMaxWidth()) {
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .background(priorityStripeColor(row.priority)),
            )
            Column(
                modifier = Modifier
                    .padding(12.dp)
                    .fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Row(verticalAlignment = Alignment.Top) {
                    Text(
                        text = row.title,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                    Spacer(Modifier.width(8.dp))
                    val timeColor = if (isOverdue) HokimiyatColors.semantic.danger
                    else MaterialTheme.colorScheme.onSurfaceVariant
                    Text(
                        text = row.deadline.atZone(zone).format(TIME_FMT),
                        style = MaterialTheme.typography.labelSmall,
                        color = timeColor,
                        fontWeight = biasedWeight(FontWeight.Medium),
                    )
                }
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    StatusDot(row.status)
                    Text(
                        text = statusLabel(row.status),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}

@Composable
private fun StatusDot(status: TaskStatus) {
    val sem = HokimiyatColors.semantic
    val color = when (status) {
        TaskStatus.Completed, TaskStatus.Archived -> sem.success
        TaskStatus.Cancelled, TaskStatus.Blocked -> sem.danger
        TaskStatus.InProgress, TaskStatus.InReview -> sem.warning
        else -> MaterialTheme.colorScheme.primary
    }
    Box(
        modifier = Modifier
            .size(8.dp)
            .clip(CircleShape)
            .background(color),
    )
}

@Composable
private fun ErrorBanner(message: String) {
    val sem = HokimiyatColors.semantic
    Surface(
        color = sem.dangerContainer,
        contentColor = sem.danger,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp),
        )
    }
}

private fun priorityStripeColor(priority: TaskPriority): Color = when (priority) {
    TaskPriority.High -> Palette.Rose500
    TaskPriority.Medium -> Palette.Amber500
    TaskPriority.Low -> Palette.Emerald500
}

// Mon-first: ISO week order so locale display strings ("Du","Mo",…) line up
// with the grid's leading-offset math.
private val WEEK_ORDER: List<DayOfWeek> = listOf(
    DayOfWeek.MONDAY,
    DayOfWeek.TUESDAY,
    DayOfWeek.WEDNESDAY,
    DayOfWeek.THURSDAY,
    DayOfWeek.FRIDAY,
    DayOfWeek.SATURDAY,
    DayOfWeek.SUNDAY,
)

private val MONTH_TITLE_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("LLLL yyyy", Locale.getDefault())
private val SHEET_TITLE_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("EEEE, d MMM", Locale.getDefault())
private val TIME_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("HH:mm", Locale.getDefault())

private val HOLIDAY_BG = Palette.Amber100
private val HOLIDAY_FG = Palette.Amber800
private val RESTDAY_BG = Palette.Rose100
private val RESTDAY_FG = Palette.Rose800

@Preview(showBackground = true)
@Composable
private fun CalendarScreenPreview() {
    val anchor = YearMonth.of(2026, 4)
    val zone = ZoneId.of("Asia/Tashkent")
    val day10 = anchor.atDay(10)
    val day15 = anchor.atDay(15)
    HokimiyatTheme {
        CalendarScreen(
            state = CalendarUiState(
                monthAnchor = anchor,
                workConfig = WorkConfig.Default,
                tasksByDay = mapOf(
                    day10 to listOf(
                        CalendarTaskRow(
                            id = "1",
                            title = "Hisobot",
                            status = TaskStatus.InProgress,
                            priority = TaskPriority.High,
                            deadline = day10.atTime(12, 0).atZone(zone).toInstant(),
                        ),
                    ),
                    day15 to (1..3).map {
                        CalendarTaskRow(
                            id = "t$it",
                            title = "Topshiriq $it",
                            status = TaskStatus.Assigned,
                            priority = TaskPriority.Medium,
                            deadline = day15.atTime(9, it * 5).atZone(zone).toInstant(),
                        )
                    },
                ),
                zone = zone,
                isLoading = false,
            ),
            onPrevMonth = {},
            onNextMonth = {},
            onSelectDay = {},
            onTaskClick = {},
        )
    }
}
