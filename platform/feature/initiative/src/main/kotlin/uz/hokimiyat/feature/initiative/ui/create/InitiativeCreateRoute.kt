package uz.hokimiyat.feature.initiative.ui.create

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts.GetMultipleContents
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [InitiativeCreateScreen].
 * Owns the system file picker via [rememberLauncherForActivityResult]
 * (GetMultipleContents — all MIME types, per-type size validation happens in ViewModel).
 */
@Composable
fun InitiativeCreateRoute(
    onBack: () -> Unit,
    onCreated: (id: String) -> Unit,
    viewModel: InitiativeCreateViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()

    val filePicker = rememberLauncherForActivityResult(GetMultipleContents()) { result: List<Uri> ->
        viewModel.onFilesPicked(result)
    }

    LaunchedEffect(state.createdId) {
        val id = state.createdId ?: return@LaunchedEffect
        viewModel.onNavigationConsumed()
        onCreated(id)
    }

    InitiativeCreateScreen(
        state = state,
        onBack = onBack,
        onTitleChanged = viewModel::onTitleChanged,
        onBodyChanged = viewModel::onBodyChanged,
        onPickFiles = { filePicker.launch("*/*") },
        onRemoveFile = viewModel::onFileRemoved,
        onSubmit = viewModel::submit,
    )
}
