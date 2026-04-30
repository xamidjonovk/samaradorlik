package uz.hokimiyat.feature.tasks.domain

import com.google.common.truth.Truth.assertThat
import org.junit.Test

class TaskFlagTest {

    @Test
    fun `fromWire round-trips every flag`() {
        for (flag in TaskFlag.entries) {
            assertThat(TaskFlag.fromWire(flag.wire)).isEqualTo(flag)
        }
    }

    @Test
    fun `fromWire returns null for unknown wire values`() {
        assertThat(TaskFlag.fromWire("")).isNull()
        assertThat(TaskFlag.fromWire("Delayed")).isNull() // case-sensitive
        assertThat(TaskFlag.fromWire("paused")).isNull()
    }

    @Test
    fun `wire values match backend TaskFlagType`() {
        // Mirror of backend/app/domains/tasks/models.py TaskFlagType.
        assertThat(TaskFlag.Delayed.wire).isEqualTo("delayed")
        assertThat(TaskFlag.Blocked.wire).isEqualTo("blocked")
        assertThat(TaskFlag.Escalated.wire).isEqualTo("escalated")
    }
}
