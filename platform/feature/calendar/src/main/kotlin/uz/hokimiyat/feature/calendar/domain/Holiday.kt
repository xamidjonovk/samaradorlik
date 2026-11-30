package uz.hokimiyat.feature.calendar.domain

import java.time.LocalDate
import java.time.MonthDay

/**
 * Domain representation of a non-working day. Backend payload exposes
 * `holiday_date` (yyyy-MM-dd) plus `is_recurring`; recurring rows match by
 * month/day every year, fixed rows by exact date.
 */
data class Holiday(
    val id: String,
    val date: LocalDate,
    val name: String,
    val isRecurring: Boolean,
)

/**
 * Pre-bucketed holiday lookup. Fixed entries are keyed by full date, recurring
 * entries by `MonthDay` so an annual holiday matches every year without
 * re-scanning the source list. Built once via [BusinessCalendar.indexHolidays]
 * and reused for each [BusinessCalendar.isWorkDay] / [BusinessCalendar.holidayFor]
 * call across a calendar render.
 */
data class HolidayIndex(
    val fixed: Map<LocalDate, Holiday>,
    val recurring: Map<MonthDay, Holiday>,
) {
    companion object {
        val Empty: HolidayIndex = HolidayIndex(emptyMap(), emptyMap())
    }
}
