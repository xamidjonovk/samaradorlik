package uz.hokimiyat.feature.tasks.ui.detail

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.FileProvider
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.io.File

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
    val reanalyzingResponseIds by viewModel.reanalyzing.collectAsStateWithLifecycle()
    val context = LocalContext.current

    // projects-3dz9: ViewModel emits an OpenAttachmentEvent once a download
    // lands in cacheDir; the route grants a scoped read URI via FileProvider
    // and hands the blob to the system viewer. Consume after launch so the
    // intent doesn't re-fire on recomposition.
    LaunchedEffect(state.openAttachment) {
        val event = state.openAttachment ?: return@LaunchedEffect
        viewModel.consumeOpenAttachment()
        openAttachment(context, File(event.filePath), event.contentType)
    }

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
        onAttachmentClicked = viewModel::onAttachmentClicked,
        onReanalyzeResponse = viewModel::reanalyzeResponse,
        reanalyzingResponseIds = reanalyzingResponseIds,
        onCreateSubtask = { state.task?.id?.let(onCreateSubtask) },
        onCommentDraftChanged = viewModel::onCommentDraftChanged,
        onCommentSubmit = viewModel::submitComment,
        onLoadOlderComments = viewModel::loadOlderComments,
        onCommentsTabActivated = viewModel::markCommentsSeen,
        onSelfComplete = viewModel::onSelfComplete,
        onApprove = viewModel::onApprove,
        onRejectRequested = viewModel::onRejectRequested,
        onRejectReasonChanged = viewModel::onRejectReasonChanged,
        onRejectCancel = viewModel::onRejectCancel,
        onRejectSubmit = viewModel::submitReject,
        onRemovalRequested = viewModel::onRemovalRequested,
        onRemovalReasonChanged = viewModel::onRemovalReasonChanged,
        onRemovalCancel = viewModel::onRemovalCancel,
        onRemovalSubmit = viewModel::submitRemovalRequest,
    )
}

private fun openAttachment(context: Context, file: File, contentType: String?) {
    val authority = "${context.packageName}.tasksfileprovider"
    val uri = try {
        FileProvider.getUriForFile(context, authority, file)
    } catch (e: IllegalArgumentException) {
        Toast.makeText(context, e.message ?: "Open failed", Toast.LENGTH_LONG).show()
        return
    }
    val mime = contentType ?: "application/octet-stream"
    val view = Intent(Intent.ACTION_VIEW).apply {
        setDataAndType(uri, mime)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    try {
        context.startActivity(view)
    } catch (_: ActivityNotFoundException) {
        Toast.makeText(context, "Hech qaysi ilova bu turdagi faylni ocha olmaydi", Toast.LENGTH_LONG).show()
    }
}
