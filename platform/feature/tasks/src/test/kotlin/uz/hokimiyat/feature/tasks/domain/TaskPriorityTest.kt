package uz.hokimiyat.feature.tasks.domain

import com.google.common.truth.Truth.assertThat
import org.junit.Test

class TaskPriorityTest {

    @Test
    fun `wire values match backend enum`() {
        assertThat(TaskPriority.High.wire).isEqualTo("high")
        assertThat(TaskPriority.Medium.wire).isEqualTo("medium")
        assertThat(TaskPriority.Low.wire).isEqualTo("low")
    }

    @Test
    fun `fromWire is the inverse of wire`() {
        for (p in TaskPriority.entries) {
            assertThat(TaskPriority.fromWire(p.wire)).isEqualTo(p)
        }
    }

    @Test
    fun `fromWire returns null for unknown values`() {
        assertThat(TaskPriority.fromWire("urgent")).isNull()
        assertThat(TaskPriority.fromWire("")).isNull()
    }

    @Test
    fun `order ranks high before medium before low`() {
        // Mirrors PRIORITY_ORDER in mobile/src/lib/taskLabels.ts — list-screen
        // tie-breaker when deadlines are equal.
        assertThat(TaskPriority.High.order).isLessThan(TaskPriority.Medium.order)
        assertThat(TaskPriority.Medium.order).isLessThan(TaskPriority.Low.order)
    }
}
