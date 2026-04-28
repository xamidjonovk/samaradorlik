package uz.hokimiyat.feature.reports.ui

import com.google.common.truth.Truth.assertThat
import org.junit.Test

/**
 * Locks the totals/YoY-delta math against `mobile/app/reports.tsx` `summary`
 * so a future refactor of the aggregator can't silently drift the KPI
 * cards or the bar chart's anchor row away from the web/mobile values.
 */
class ReportSummaryTest {

    private fun row(
        userId: String,
        assigned: Int,
        done: Int,
        completionPct: Double,
        avgDelayHours: Double,
        blockers: Int,
    ) = KpiRow(
        userId = userId,
        fullName = userId,
        email = "$userId@gov.uz",
        departmentId = null,
        assigned = assigned,
        done = done,
        completionPct = completionPct,
        avgDelayHours = avgDelayHours,
        blockers = blockers,
        score = 0.0,
    )

    @Test
    fun `from sums totals and computes YoY delta from current vs prior window`() {
        val current = listOf(
            row("a", assigned = 10, done = 7, completionPct = 70.0, avgDelayHours = 4.0, blockers = 1),
            row("b", assigned = 5, done = 5, completionPct = 100.0, avgDelayHours = 0.0, blockers = 0),
        )
        val yoy = listOf(
            row("a", assigned = 10, done = 5, completionPct = 50.0, avgDelayHours = 6.0, blockers = 2),
            row("b", assigned = 4, done = 2, completionPct = 50.0, avgDelayHours = 1.0, blockers = 1),
        )

        val summary = ReportSummary.from(current = current, yoy = yoy)

        assertThat(summary.peopleCount).isEqualTo(2)
        assertThat(summary.assigned).isEqualTo(15)
        assertThat(summary.done).isEqualTo(12)
        assertThat(summary.blockers).isEqualTo(1)
        // 12/15 = 80%
        assertThat(summary.completionPct).isWithin(0.001).of(80.0)
        // (4+0)/2 = 2h
        assertThat(summary.avgDelayHours).isWithin(0.001).of(2.0)
        // current 80% − yoy 7/14=50% = +30
        assertThat(summary.deltaCompletionPct).isWithin(0.001).of(30.0)
    }

    @Test
    fun `from handles zero-assigned current as 0 percent without divide by zero`() {
        val empty = emptyList<KpiRow>()
        val yoy = listOf(row("a", 5, 5, 100.0, 0.0, 0))

        val summary = ReportSummary.from(current = empty, yoy = yoy)

        assertThat(summary.peopleCount).isEqualTo(0)
        assertThat(summary.completionPct).isEqualTo(0.0)
        assertThat(summary.avgDelayHours).isEqualTo(0.0)
        // 0% − 100% YoY = −100
        assertThat(summary.deltaCompletionPct).isWithin(0.001).of(-100.0)
    }
}
