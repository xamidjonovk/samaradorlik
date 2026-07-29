package uz.hokimiyat.feature.tasks.domain

import com.google.common.truth.Truth.assertThat
import org.junit.Test

/**
 * samaradorlik-hpj — the six effort buckets must round-trip against the exact
 * backend wire literals, and their upper bounds must match
 * `EFFORT_UPPER_BOUND_HOURS` in `backend/app/domains/tasks/models.py`. A drift
 * on either side silently changes when the watchdog decides a task is at risk.
 */
class EffortRangeTest {

    @Test
    fun `wire values match the backend enum verbatim`() {
        assertThat(EffortRange.entries.map { it.wire }).containsExactly(
            "<1h", "1-4h", "1 day", "2-3 days", "4-7 days", ">1 week",
        ).inOrder()
    }

    @Test
    fun `fromWire round-trips every bucket`() {
        EffortRange.entries.forEach { range ->
            assertThat(EffortRange.fromWire(range.wire)).isEqualTo(range)
        }
    }

    @Test
    fun `fromWire returns null for an unmodelled bucket`() {
        // Degrade rather than crash if the backend adds a range we don't know.
        assertThat(EffortRange.fromWire("3 months")).isNull()
        // A slugified value must NOT resolve — it would mean someone
        // "tidied" the wire format and broken the contract.
        assertThat(EffortRange.fromWire("lt_1h")).isNull()
    }

    @Test
    fun `upper bounds mirror the backend hour mapping`() {
        assertThat(EffortRange.LessThanHour.upperBoundHours).isEqualTo(1)
        assertThat(EffortRange.OneToFourHours.upperBoundHours).isEqualTo(4)
        assertThat(EffortRange.OneDay.upperBoundHours).isEqualTo(24)
        assertThat(EffortRange.TwoToThreeDays.upperBoundHours).isEqualTo(72)
        assertThat(EffortRange.FourToSevenDays.upperBoundHours).isEqualTo(168)
        assertThat(EffortRange.MoreThanWeek.upperBoundHours).isEqualTo(336)
    }

    @Test
    fun `upper bounds increase monotonically`() {
        val bounds = EffortRange.entries.map { it.upperBoundHours }
        assertThat(bounds).isInOrder()
    }
}
