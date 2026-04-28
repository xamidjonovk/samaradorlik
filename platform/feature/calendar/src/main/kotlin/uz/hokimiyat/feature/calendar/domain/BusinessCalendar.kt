package uz.hokimiyat.feature.calendar.domain

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.MonthDay
import javax.inject.Inject

/**
 * Working-day arithmetic. Pure-Kotlin port of
 * `mobile/src/lib/businessCalendar.ts` — the JS code drives off
 * `Date.getDay()` (Sun=0…Sat=6); we use [DayOfWeek] (Mon=1…Sun=7) and
 * subtract 1 to land on the backend's Mon=0…Sun=6 convention.
 */
class BusinessCalendar @Inject constructor() {

    /** Convert ISO [DayOfWeek] (Mon=1..Sun=7) to backend day index (Mon=0..Sun=6). */
    fun backendDay(dayOfWeek: DayOfWeek): Int = dayOfWeek.value - 1

    /**
     * Bucket [holidays] into a fast-lookup index. Recurring entries are
     * stored by [MonthDay] so they match every year; fixed entries by full
     * [LocalDate]. Duplicate keys keep the last entry — callers should
     * dedupe upstream if that matters.
     */
    fun indexHolidays(holidays: List<Holiday>): HolidayIndex {
        if (holidays.isEmpty()) return HolidayIndex.Empty
        val fixed = LinkedHashMap<LocalDate, Holiday>()
        val recurring = LinkedHashMap<MonthDay, Holiday>()
        for (h in holidays) {
            if (h.isRecurring) {
                recurring[MonthDay.from(h.date)] = h
            } else {
                fixed[h.date] = h
            }
        }
        return HolidayIndex(fixed, recurring)
    }

    /** Returns the holiday on [date], if any. Fixed dates win over recurring. */
    fun holidayFor(date: LocalDate, index: HolidayIndex): Holiday? =
        index.fixed[date] ?: index.recurring[MonthDay.from(date)]

    /**
     * `true` iff [date] is a working day under [config] and not eclipsed by a
     * holiday in [index]. Mirrors the JS `isWorkDay` predicate.
     */
    fun isWorkDay(date: LocalDate, config: WorkConfig, index: HolidayIndex): Boolean {
        if (backendDay(date.dayOfWeek) !in config.workDays) return false
        if (holidayFor(date, index) != null) return false
        return true
    }
}
