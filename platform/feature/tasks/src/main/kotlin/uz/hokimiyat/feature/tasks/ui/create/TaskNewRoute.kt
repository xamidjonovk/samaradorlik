package uz.hokimiyat.feature.tasks.ui.create

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [TaskNewScreen]. Owns the [TaskNewViewModel],
 * forwards form callbacks, and routes to the new task's detail screen on
 * successful create. Wired into the NavHost in `app:nav`.
 */
@Composable
fun TaskNewRoute(
    onBack: () -> Unit,
    onTaskCreated: (taskId: String) -> Unit,
    viewModel: TaskNewViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    LaunchedEffect(state.createdTaskId) {
        val id = state.createdTaskId ?: return@LaunchedEffect
        viewModel.onNavigationConsumed()
        onTaskCreated(id)
    }

    TaskNewScreen(
        state = state,
        onBack = onBack,
        onTitleChanged = viewModel::onTitleChanged,
        onDescriptionChanged = viewModel::onDescriptionChanged,
        onPriorityChanged = viewModel::onPriorityChanged,
        onDeadlinePresetChanged = viewModel::onDeadlinePresetChanged,
        onDeadlineCustomChanged = viewModel::onDeadlineCustomChanged,
        onAssigneeSearchChanged = viewModel::onAssigneeSearchChanged,
        onAssigneeToggled = viewModel::onAssigneeToggled,
        onRetryLoadUsers = viewModel::retryLoadUsers,
        onSubmit = viewModel::submit,
    )
}
