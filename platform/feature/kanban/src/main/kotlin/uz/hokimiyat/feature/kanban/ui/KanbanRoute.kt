package uz.hokimiyat.feature.kanban.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [KanbanScreen]. Owns the [KanbanViewModel] and
 * forwards card taps to the navigator. Wired into the NavHost in
 * `app:nav` (HokimiyatNavHost.kt).
 */
@Composable
fun KanbanRoute(
    onTaskClick: (taskId: String) -> Unit,
    viewModel: KanbanViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    KanbanScreen(
        state = state,
        onRefresh = viewModel::refresh,
        onCardDropped = viewModel::onCardDropped,
        onTaskClick = onTaskClick,
        onDismissMoveError = viewModel::dismissMoveError,
        onSearchQueryChange = viewModel::onSearchQueryChange,
        onSortChange = viewModel::onSortChange,
        onPriorityFilter = viewModel::onPriorityFilter,
        onTypeFilter = viewModel::onTypeFilter,
        onToggleColumn = viewModel::onToggleColumn,
        onClearFilters = viewModel::onClearFilters,
        onApplyView = viewModel::applyView,
        onSaveCurrentAsView = viewModel::saveCurrentAsView,
        onUpdateActiveView = viewModel::updateActiveView,
        onDeleteView = viewModel::deleteView,
        onDismissSaveError = viewModel::dismissSaveError,
    )
}
