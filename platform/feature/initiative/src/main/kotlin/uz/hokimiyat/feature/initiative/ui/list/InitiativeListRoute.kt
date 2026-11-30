package uz.hokimiyat.feature.initiative.ui.list

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [InitiativeListScreen]. Owns the
 * [InitiativeListViewModel] and forwards row / FAB taps to the navigator.
 */
@Composable
fun InitiativeListRoute(
    onItemClick: (id: String) -> Unit,
    onCreate: () -> Unit,
    canCreate: Boolean,
    viewModel: InitiativeListViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    InitiativeListScreen(
        state = state,
        onStatusFilter = viewModel::onStatusFilter,
        onRefresh = viewModel::refresh,
        onItemClick = onItemClick,
        onCreate = onCreate,
        canCreate = canCreate,
    )
}
