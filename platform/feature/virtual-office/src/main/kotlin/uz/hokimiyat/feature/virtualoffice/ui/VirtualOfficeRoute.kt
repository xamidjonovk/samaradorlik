package uz.hokimiyat.feature.virtualoffice.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/**
 * Stateful entry point for [VirtualOfficeScreen].
 *
 * Owns:
 * - [VirtualOfficeViewModel] via Hilt
 * - RECORD_AUDIO runtime permission lifecycle via [rememberLauncherForActivityResult]
 *
 * The mic button in [VirtualOfficeScreen] triggers [onMicClick], which:
 *  1. Checks whether RECORD_AUDIO is already granted.
 *  2. If granted → starts/stops recording directly.
 *  3. If not granted → launches the system permission dialog; recording
 *     starts automatically if the user grants it.
 */
@Composable
fun VirtualOfficeRoute(
    onBack: () -> Unit,
    viewModel: VirtualOfficeViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current

    val permissionLauncher = rememberLauncherForActivityResult(RequestPermission()) { granted ->
        if (granted) {
            viewModel.startRecording()
        }
    }

    val onMicClick: () -> Unit = if (state.isRecording) {
        { viewModel.stopRecording() }
    } else {
        {
            val permission = Manifest.permission.RECORD_AUDIO
            if (ContextCompat.checkSelfPermission(context, permission) ==
                PackageManager.PERMISSION_GRANTED
            ) {
                viewModel.startRecording()
            } else {
                permissionLauncher.launch(permission)
            }
        }
    }

    VirtualOfficeScreen(
        state = state,
        onBack = onBack,
        onChatDraftChanged = viewModel::onChatDraftChanged,
        onSendChat = viewModel::sendChat,
        onStartRecording = onMicClick,
        onStopRecording = onMicClick,
    )
}
