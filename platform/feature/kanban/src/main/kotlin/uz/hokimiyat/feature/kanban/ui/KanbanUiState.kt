package uz.hokimiyat.feature.kanban.ui

import java.time.Instant
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.kanban.domain.KanbanViewConfig
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskType

/**
 * Kanban screen state. Mirrors the runtime scope of `mobile/app/kanban.tsx`:
 * paged columns over the filtered + sorted task aggregate, plus the
 * SavedView CRUD surface (P5.3) — applying / saving / updating / deleting
 * named board configurations against `/saved-views?scope=kanban`.
 *
 * `moveError` is a soft toast: a status mutation rejected by the transition
 * gate or the server. Cleared by the VM on a successful move or after the
 * screen times the banner out.
 */
data class KanbanUiState(
    val columns: List<KanbanColumn> = emptyList(),
    val viewConfig: KanbanViewConfig = KanbanViewConfig(),
    val savedViews: List<KanbanSavedView> = emptyList(),
    val activeViewId: String? = null,
    val isDirty: Boolean = false,
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val error: AppError? = null,
    val moveError: KanbanMoveError? = null,
    val saveError: KanbanSaveError? = null,
)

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
    val flags: List<TaskFlag>,
    val assignees: List<KanbanAssigneeChip>,
)

data class KanbanAssigneeChip(
    val userId: String,
    val initial: String,
)

/**
 * Flat projection of [SavedViewDto] used by the picker sheet — the screen
 * never needs the raw JSON config; the VM applies it directly.
 */
data class KanbanSavedView(
    val id: String,
    val name: String,
)

sealed interface KanbanMoveError {
    /** Client-side gate refused — illegal transition or one needing a reason. */
    data object IllegalTransition : KanbanMoveError

    /** Server (or transport) refused — surface the underlying [AppError]. */
    data class Server(val cause: AppError) : KanbanMoveError
}

sealed interface KanbanSaveError {
    /** Server returned 409 — a saved view with that name already exists. */
    data object Duplicate : KanbanSaveError

    /** Any other failure path (network, 5xx, …). */
    data class Other(val cause: AppError) : KanbanSaveError
}
