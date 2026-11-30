package uz.hokimiyat.feature.tasks.domain

import com.google.common.truth.Truth.assertThat
import org.junit.Test

class TaskTransitionsUseCaseTest {

    private val useCase = TaskTransitionsUseCase()

    @Test
    fun `allowed transitions match the backend matrix`() {
        // 1:1 with backend STATUS_TRANSITIONS in
        // backend/app/domains/tasks/models.py per TASK_FLOW.md §3-§4.
        assertThat(useCase.allowedTransitions(TaskStatus.Created))
            .containsExactly(TaskStatus.Assigned, TaskStatus.Cancelled)
        assertThat(useCase.allowedTransitions(TaskStatus.Locked)).isEmpty()
        assertThat(useCase.allowedTransitions(TaskStatus.Assigned))
            .containsExactly(TaskStatus.InProgress, TaskStatus.Cancelled)
        assertThat(useCase.allowedTransitions(TaskStatus.InProgress))
            .containsExactly(TaskStatus.InReview, TaskStatus.Cancelled)
        assertThat(useCase.allowedTransitions(TaskStatus.InReview))
            .containsExactly(TaskStatus.Completed, TaskStatus.InProgress, TaskStatus.Cancelled)
        assertThat(useCase.allowedTransitions(TaskStatus.Blocked)).isEmpty()
        assertThat(useCase.allowedTransitions(TaskStatus.Completed))
            .containsExactly(TaskStatus.Archived)
        assertThat(useCase.allowedTransitions(TaskStatus.Cancelled))
            .containsExactly(TaskStatus.Archived)
        assertThat(useCase.allowedTransitions(TaskStatus.Archived)).isEmpty()
    }

    @Test
    fun `canTransition is true for each allowed pair`() {
        for (from in TaskStatus.entries) {
            for (to in useCase.allowedTransitions(from)) {
                assertThat(useCase.canTransition(from, to)).isTrue()
            }
        }
    }

    @Test
    fun `canTransition is false for self-loops and disallowed pairs`() {
        for (status in TaskStatus.entries) {
            assertThat(useCase.canTransition(status, status)).isFalse()
        }

        // Spot-check illegal jumps.
        assertThat(useCase.canTransition(TaskStatus.Created, TaskStatus.Completed)).isFalse()
        assertThat(useCase.canTransition(TaskStatus.Archived, TaskStatus.InProgress)).isFalse()
        assertThat(useCase.canTransition(TaskStatus.Assigned, TaskStatus.Completed)).isFalse()
        assertThat(useCase.canTransition(TaskStatus.Completed, TaskStatus.InProgress)).isFalse()
        assertThat(useCase.canTransition(TaskStatus.Locked, TaskStatus.Assigned)).isFalse()
    }

    @Test
    fun `needsReason fires only when cancelling`() {
        // §12: cancellation captures cancellation_reason. No other transition
        // requires a reason on this client.
        assertThat(useCase.needsReason(TaskStatus.Created, TaskStatus.Cancelled)).isTrue()
        assertThat(useCase.needsReason(TaskStatus.Assigned, TaskStatus.Cancelled)).isTrue()
        assertThat(useCase.needsReason(TaskStatus.InProgress, TaskStatus.Cancelled)).isTrue()
        assertThat(useCase.needsReason(TaskStatus.InReview, TaskStatus.Cancelled)).isTrue()
    }

    @Test
    fun `needsReason is silent for non-cancel transitions`() {
        assertThat(useCase.needsReason(TaskStatus.Created, TaskStatus.Assigned)).isFalse()
        assertThat(useCase.needsReason(TaskStatus.InProgress, TaskStatus.InReview)).isFalse()
        assertThat(useCase.needsReason(TaskStatus.InReview, TaskStatus.Completed)).isFalse()
        assertThat(useCase.needsReason(TaskStatus.Completed, TaskStatus.Archived)).isFalse()
    }

    @Test
    fun `fromWire round-trips every enum value`() {
        for (status in TaskStatus.entries) {
            assertThat(TaskStatus.fromWire(status.wire)).isEqualTo(status)
        }
    }

    @Test
    fun `fromWire returns null for unknown wire values`() {
        assertThat(TaskStatus.fromWire("")).isNull()
        assertThat(TaskStatus.fromWire("Created")).isNull() // case-sensitive
        assertThat(TaskStatus.fromWire("paused")).isNull()
        // Pre-rename wire values must no longer resolve.
        assertThat(TaskStatus.fromWire("blocker")).isNull()
        assertThat(TaskStatus.fromWire("review")).isNull()
        assertThat(TaskStatus.fromWire("done")).isNull()
        assertThat(TaskStatus.fromWire("overdue")).isNull()
    }
}
