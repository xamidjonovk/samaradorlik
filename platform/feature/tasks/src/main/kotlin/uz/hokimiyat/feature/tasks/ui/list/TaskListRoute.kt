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
        onTaskClick = { taskId ->
            // projects-raq5: clearing the unread dot uses the row's currently-known
            // last_comment_at, so any newer comments arriving after this tap still
            // surface as unread on next render.
            val opened = state.items.firstOrNull { it.id == taskId }
            viewModel.onTaskOpened(taskId, opened?.lastCommentAt)
            onTaskClick(taskId)
        },
        onCreateTask = onCreateTask,
        canCreateTask = canCreateTask,
    )
}
