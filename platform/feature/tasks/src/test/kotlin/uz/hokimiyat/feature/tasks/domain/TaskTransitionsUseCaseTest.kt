package uz.hokimiyat.feature.tasks.domain

import com.google.common.truth.Truth.assertThat
import org.junit.Test

class TaskTransitionsUseCaseTest {

    private val useCase = TaskTransitionsUseCase()

    @Test
    fun `allowed transitions match the backend matrix`() {
        // 1:1 with mobile/src/lib/taskTransitions.ts STATUS_TRANSITIONS.
        assertThat(useCase.allowedTransitions(TaskStatus.Created))
            .containsExactly(TaskStatus.Assigned)
        assertThat(useCase.allowedTransitions(TaskStatus.Assigned))
            .containsExactly(TaskStatus.InProgress, TaskStatus.Overdue)
        assertThat(useCase.allowedTransitions(TaskStatus.InProgress))
            .containsExactly(TaskStatus.Blocker, TaskStatus.Review, TaskStatus.Overdue)
        assertThat(useCase.allowedTransitions(TaskStatus.Blocker))
            .containsExactly(TaskStatus.InProgress)
        assertThat(useCase.allowedTransitions(TaskStatus.Review))
            .containsExactly(TaskStatus.Done, TaskStatus.InProgress)
        assertThat(useCase.allowedTransitions(TaskStatus.Overdue))
            .containsExactly(TaskStatus.InProgress, TaskStatus.Archived)
        assertThat(useCase.allowedTransitions(TaskStatus.Done))
            .containsExactly(TaskStatus.Archived)
        assertThat(useCase.allowedTransitions(TaskStatus.Archived))
            .isEmpty()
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
        // Self-loops are never allowed by the matrix.
        for (status in TaskStatus.entries) {
            assertThat(useCase.canTransition(status, status)).isFalse()
        }

        // Spot-check a few illegal jumps that have caught real bugs in the
        // backend test suite (created→done, archived→anything, blocker→done).
        assertThat(useCase.canTransition(TaskStatus.Created, TaskStatus.Done)).isFalse()
        assertThat(useCase.canTransition(TaskStatus.Archived, TaskStatus.InProgress)).isFalse()
        assertThat(useCase.canTransition(TaskStatus.Blocker, TaskStatus.Done)).isFalse()
        assertThat(useCase.canTransition(TaskStatus.Done, TaskStatus.InProgress)).isFalse()
    }

    @Test
    fun `needsReason fires whenever overdue is involved`() {
        // Mirrors mobile rule: any transition into or out of Overdue requires
        // a reason before the API will accept it.
        assertThat(useCase.needsReason(TaskStatus.InProgress, TaskStatus.Overdue)).isTrue()
        assertThat(useCase.needsReason(TaskStatus.Assigned, TaskStatus.Overdue)).isTrue()
        assertThat(useCase.needsReason(TaskStatus.Overdue, TaskStatus.InProgress)).isTrue()
        assertThat(useCase.needsReason(TaskStatus.Overdue, TaskStatus.Archived)).isTrue()
    }

    @Test
    fun `needsReason is silent for non-overdue transitions`() {
        assertThat(useCase.needsReason(TaskStatus.Created, TaskStatus.Assigned)).isFalse()
        assertThat(useCase.needsReason(TaskStatus.InProgress, TaskStatus.Review)).isFalse()
        assertThat(useCase.needsReason(TaskStatus.Review, TaskStatus.Done)).isFalse()
        assertThat(useCase.needsReason(TaskStatus.Done, TaskStatus.Archived)).isFalse()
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
    }
}
