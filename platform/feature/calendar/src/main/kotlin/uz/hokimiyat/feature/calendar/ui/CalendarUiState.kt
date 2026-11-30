package uz.hokimiyat.feature.calendar.ui

import java.time.Instant
import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneId
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.calendar.domain.HolidayIndex
import uz.hokimiyat.feature.calendar.domain.WorkConfig
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus

/**
 * Screen state for `CalendarScreen`. Mirrors the read scope of
 * `mobile/app/calendar.tsx`: month anchor + selected day, work-config and
 * holiday index for shading, and tasks bucketed by deadline date.
 *
 * `selectedDate` drives the inline panel below the grid — `null` means
 * the panel falls back to today.
 */
data class CalendarUiState(
    val monthAnchor: YearMonth = YearMonth.now(),
    val selectedDate: LocalDate? = null,
    val workConfig: WorkConfig = WorkConfig.Default,
    val holidayIndex: HolidayIndex = HolidayIndex.Empty,
    val tasksByDay: Map<LocalDate, List<CalendarTaskRow>> = emptyMap(),
    val zone: ZoneId = ZoneId.of(WorkConfig.Default.timezone),
    val isLoading: Boolean = true,
    val error: AppError? = null,
)

/**
 * Flat task projection rendered in the day panel. Kept separate from
 * `TaskListItem` so the calendar layer doesn't depend on assignee plumbing.
 */
data class CalendarTaskRow(
    val id: String,
    val title: String,
    val status: TaskStatus,
    val priority: TaskPriority,
    val deadline: Instant,
)
