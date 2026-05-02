package uz.hokimiyat.feature.tasks.ui.list

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [TaskListScreen]. Owns the [TaskListViewModel]
 * and forwards row taps to the navigator. Wired into the NavHost in
 * `app:nav` (see TasksRoute in app/src/main/.../navigation/).
 */
@Composable
fun TaskListRoute(
    onTaskClick: (taskId: String) -> Unit,
    onCreateTask: () -> Unit,
    canCreateTask: Boolean,
    viewModel: TaskListViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    TaskListScreen(
        state = state,
        onStatusFilter = viewModel::onStatusFilter,
        onPriorityFilter = viewModel::onPriorityFilter,
        onSearchQueryChange = viewModel::onSearchQueryChange,
        onRefresh = viewModel::refresh,
        onTaskClick = onTaskClick,
        onCreateTask = onCreateTask,
        canCreateTask = canCreateTask,
    )
}
