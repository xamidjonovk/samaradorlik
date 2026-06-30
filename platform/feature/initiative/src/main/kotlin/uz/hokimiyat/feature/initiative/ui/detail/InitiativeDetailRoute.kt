package uz.hokimiyat.feature.initiative.ui.detail

import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.core.content.FileProvider
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.io.File
import androidx.compose.ui.platform.LocalContext

/**
 * Stateful entry point for [InitiativeDetailScreen].
 * Opens downloaded files via FileProvider + ACTION_VIEW.
 */
@Composable
fun InitiativeDetailRoute(
    onBack: () -> Unit,
    viewModel: InitiativeDetailViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current

    // File picker for initiative:manage_files upload. GetContent returns a
    // content:// Uri; the repository streams it to MinIO via multipart.
    val pickFile = rememberLauncherForActivityResult(
        ActivityResultContracts.GetContent(),
    ) { uri -> uri?.let(viewModel::uploadFile) }

    // Consume open-file event and launch viewer intent.
    LaunchedEffect(state.openFilePath) {
        val path = state.openFilePath ?: return@LaunchedEffect
        viewModel.consumeOpenFile()
        runCatching {
            val file = File(path)
            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                file,
            )
            val intent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, context.contentResolver.getType(uri) ?: "*/*")
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            context.startActivity(Intent.createChooser(intent, file.name))
        }
    }

    InitiativeDetailScreen(
        state = state,
        onBack = onBack,
        onSubmit = viewModel::submit,
        onShowDecidePanel = viewModel::onShowDecidePanel,
        onDecideReasonChanged = viewModel::onDecideReasonChanged,
        onDecide = viewModel::decide,
        onShowSharePanel = viewModel::onShowSharePanel,
        onSubmitShare = viewModel::submitShare,
        onDownloadFile = viewModel::onDownloadFile,
        onPickFile = { pickFile.launch("*/*") },
    )
}
