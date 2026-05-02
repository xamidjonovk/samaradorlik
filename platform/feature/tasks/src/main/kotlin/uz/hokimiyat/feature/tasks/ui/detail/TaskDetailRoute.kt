package uz.hokimiyat.feature.tasks.ui.detail

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [TaskDetailScreen]. Hilt instantiates the
 * ViewModel and passes the `id` nav arg via SavedStateHandle. Wired into
 * the NavHost in `app:nav` (see Route.TaskDetail).
 */
@Composable
fun TaskDetailRoute(
    onBack: () -> Unit,
    onCreateSubtask: (parentTaskId: String) -> Unit,
    viewModel: TaskDetailViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    TaskDetailScreen(
        state = state,
        onBack = onBack,
        onRefresh = viewModel::refresh,
        onTransitionRequested = viewModel::onTransitionRequested,
        onReasonChanged = viewModel::onReasonChanged,
        onTransitionCancel = viewModel::onTransitionCancel,
        onTransitionSubmit = viewModel::submitTransition,
        onResponseCommentChanged = viewModel::onResponseCommentChanged,
        onResponseFilesPicked = viewModel::onResponseFilesPicked,
        onResponseFileRemoved = viewModel::onResponseFileRemoved,
        onResponseSubmit = viewModel::submitResponse,
        onCreateSubtask = { state.task?.id?.let(onCreateSubtask) },
    )
}
