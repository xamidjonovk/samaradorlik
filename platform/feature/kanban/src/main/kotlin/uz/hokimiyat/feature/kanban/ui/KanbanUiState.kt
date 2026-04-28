package uz.hokimiyat.feature.kanban.ui

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

/**
 * Kanban screen state. Mirrors the runtime scope of `mobile/app/kanban.tsx`
 * reduced to what P5.2 renders — full saved-views + filter chip bar lands
 * with P5.3.
 *
 * `moveError` is a soft toast: a status mutation rejected by the transition
 * gate or the server. Cleared by the VM on a successful move or after the
 * screen times the banner out.
 */
data class KanbanUiState(
    val columns: List<KanbanColumn> = emptyList(),
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val error: AppError? = null,
    val moveError: KanbanMoveError? = null,
)

sealed interface KanbanMoveError {
    /** Client-side gate refused — illegal transition or one needing a reason. */
    data object IllegalTransition : KanbanMoveError

    /** Server (or transport) refused — surface the underlying [AppError]. */
    data class Server(val cause: AppError) : KanbanMoveError
}

data class KanbanColumn(
    val status: TaskStatus,
    val cards: List<KanbanUiCard>,
)

data class KanbanUiCard(
    val id: String,
    val title: String,
    val status: TaskStatus,
    val priority: TaskPriority,
    val type: TaskType,
    val deadline: Instant?,
    val activeBlockerCount: Int,
    val assignees: List<KanbanAssigneeChip>,
)

data class KanbanAssigneeChip(
    val userId: String,
    val initial: String,
)
