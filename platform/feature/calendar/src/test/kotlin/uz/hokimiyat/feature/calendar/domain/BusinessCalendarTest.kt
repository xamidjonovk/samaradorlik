package uz.hokimiyat.feature.calendar.domain

import com.google.common.truth.Truth.assertThat
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.MonthDay
import org.junit.Test

class BusinessCalendarTest {

    private val calendar = BusinessCalendar()

    @Test
    fun `backendDay maps ISO weekdays to Mon=0 Sun=6`() {
        assertThat(calendar.backendDay(DayOfWeek.MONDAY)).isEqualTo(0)
        assertThat(calendar.backendDay(DayOfWeek.TUESDAY)).isEqualTo(1)
        assertThat(calendar.backendDay(DayOfWeek.FRIDAY)).isEqualTo(4)
        assertThat(calendar.backendDay(DayOfWeek.SATURDAY)).isEqualTo(5)
        assertThat(calendar.backendDay(DayOfWeek.SUNDAY)).isEqualTo(6)
    }

    @Test
    fun `indexHolidays splits fixed vs recurring entries`() {
        val newYear = Holiday("h1", LocalDate.of(2026, 1, 1), "Yangi yil", isRecurring = true)
        val ramadan = Holiday("h2", LocalDate.of(2026, 4, 15), "Ramazon hayit", isRecurring = false)

        val index = calendar.indexHolidays(listOf(newYear, ramadan))

        assertThat(index.recurring).containsExactly(MonthDay.of(1, 1), newYear)
        assertThat(index.fixed).containsExactly(LocalDate.of(2026, 4, 15), ramadan)
    }

    @Test
    fun `indexHolidays returns the shared empty index when input is empty`() {
        // Cheap reference-equality check — no allocation for the common path.
        assertThat(calendar.indexHolidays(emptyList())).isSameInstanceAs(HolidayIndex.Empty)
    }

    @Test
    fun `holidayFor matches fixed dates exactly and recurring dates by month-day`() {
        val annual = Holiday("h1", LocalDate.of(2020, 9, 1), "Mustaqillik", isRecurring = true)
        val once = Holiday("h2", LocalDate.of(2026, 4, 15), "Ramazon hayit", isRecurring = false)
        val index = calendar.indexHolidays(listOf(annual, once))

        // Recurring annual matches the same MM-DD across years.
        assertThat(calendar.holidayFor(LocalDate.of(2026, 9, 1), index)).isEqualTo(annual)
        assertThat(calendar.holidayFor(LocalDate.of(2030, 9, 1), index)).isEqualTo(annual)

        // Fixed only matches the exact year+date.
        assertThat(calendar.holidayFor(LocalDate.of(2026, 4, 15), index)).isEqualTo(once)
        assertThat(calendar.holidayFor(LocalDate.of(2027, 4, 15), index)).isNull()

        // Non-holiday day.
        assertThat(calendar.holidayFor(LocalDate.of(2026, 5, 5), index)).isNull()
    }

    @Test
    fun `holidayFor prefers fixed entries over recurring ones on the same MM-DD`() {
        val annual = Holiday("annual", LocalDate.of(2020, 9, 1), "Annual", isRecurring = true)
        val override2026 = Holiday("override", LocalDate.of(2026, 9, 1), "Override", isRecurring = false)
        val index = calendar.indexHolidays(listOf(annual, override2026))

        assertThat(calendar.holidayFor(LocalDate.of(2026, 9, 1), index)).isEqualTo(override2026)
        // Other years still hit the recurring entry.
        assertThat(calendar.holidayFor(LocalDate.of(2027, 9, 1), index)).isEqualTo(annual)
    }

    @Test
    fun `isWorkDay treats weekends as non-working under the default config`() {
        val saturday = LocalDate.of(2026, 5, 2)
        val sunday = LocalDate.of(2026, 5, 3)
        val monday = LocalDate.of(2026, 5, 4)

        assertThat(calendar.isWorkDay(saturday, WorkConfig.Default, HolidayIndex.Empty)).isFalse()
        assertThat(calendar.isWorkDay(sunday, WorkConfig.Default, HolidayIndex.Empty)).isFalse()
        assertThat(calendar.isWorkDay(monday, WorkConfig.Default, HolidayIndex.Empty)).isTrue()
    }

    @Test
    fun `isWorkDay treats holidays as non-working even on weekdays`() {
        val annualNewYear = Holiday("h", LocalDate.of(2020, 1, 1), "Yangi yil", isRecurring = true)
        val index = calendar.indexHolidays(listOf(annualNewYear))

        // 2026-01-01 is a Thursday — without the holiday it would be a work day.
        assertThat(calendar.isWorkDay(LocalDate.of(2026, 1, 1), WorkConfig.Default, index)).isFalse()
    }

    @Test
    fun `isWorkDay honours custom work_days sets`() {
        // Sat+Sun shift: e.g. a 6-day week including Saturday but excluding Sunday.
        val sixDay = WorkConfig.Default.copy(workDays = setOf(0, 1, 2, 3, 4, 5))
        assertThat(calendar.isWorkDay(LocalDate.of(2026, 5, 2), sixDay, HolidayIndex.Empty)).isTrue()
        assertThat(calendar.isWorkDay(LocalDate.of(2026, 5, 3), sixDay, HolidayIndex.Empty)).isFalse()
    }

    @Test
    fun `default config matches the mobile constant`() {
        // Spot check so the port can't silently drift from the JS source.
        assertThat(WorkConfig.Default.workStartHour).isEqualTo(9)
        assertThat(WorkConfig.Default.workEndHour).isEqualTo(18)
        assertThat(WorkConfig.Default.workDays).containsExactly(0, 1, 2, 3, 4)
        assertThat(WorkConfig.Default.timezone).isEqualTo("Asia/Tashkent")
    }
}
