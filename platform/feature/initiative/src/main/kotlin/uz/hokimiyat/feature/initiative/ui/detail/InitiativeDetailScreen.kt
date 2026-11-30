package uz.hokimiyat.feature.initiative.ui.detail

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.network.api.InitiativeFileDto
import uz.hokimiyat.feature.initiative.ui.list.initiativeStatusChipColors
import uz.hokimiyat.feature.initiative.ui.list.initiativeStatusLabel

/**
 * Stateless Initiative detail screen.
 * Renders title, body, status, files, and contextual action panels:
 *   - Creator: Submit button when status = draft
 *   - Dept head: Approve / Reject when status = new
 *   - Dept head: Share panel when status = approved
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun InitiativeDetailScreen(
    state: InitiativeDetailUiState,
    onBack: () -> Unit,
    onSubmit: () -> Unit,
    onShowDecidePanel: (Boolean) -> Unit,
    onDecideReasonChanged: (String) -> Unit,
    onDecide: (decision: String) -> Unit,
    onShowSharePanel: (Boolean) -> Unit,
    onSubmitShare: () -> Unit,
    onDownloadFile: (fileId: String, fileName: String) -> Unit,
    onPickFile: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            TopAppBar(
                title = { Text("Tashabbus", fontWeight = biasedWeight(FontWeight.SemiBold)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Outlined.ArrowBack, contentDescription = "Orqaga")
                    }
                },
            )

            when {
                state.isLoading && state.initiative == null -> {
                    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator()
                    }
                }
                state.error != null && state.initiative == null -> {
                    Box(
                        Modifier.fillMaxSize().padding(24.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = state.error.toString(),
                            style = MaterialTheme.typography.bodyMedium,
                            color = HokimiyatColors.semantic.danger,
                        )
                    }
                }
                else -> {
                    val item = state.initiative
                    PullToRefreshBox(
                        isRefreshing = state.isRefreshing,
                        onRefresh = { /* forwarded via Route */ },
                        modifier = Modifier.fillMaxSize(),
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxSize()
                                .verticalScroll(rememberScrollState())
                                .padding(16.dp),
                            verticalArrangement = Arrangement.spacedBy(16.dp),
                        ) {
                            if (item != null) {
                                InitiativeHeader(item = item)
                                if (!item.body.isNullOrBlank()) {
                                    Text(
                                        text = item.body,
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = MaterialTheme.colorScheme.onSurface,
                                    )
                                }
                                if (item.files.isNotEmpty()) {
                                    FilesSection(
                                        files = item.files,
                                        downloadingFileId = state.downloadingFileId,
                                        onDownload = onDownloadFile,
                                    )
                                }
                                // File upload (initiative:manage_files)
                                if (item.canUpload) {
                                    OutlinedButton(
                                        onClick = onPickFile,
                                        enabled = !state.isUploadingFile,
                                        modifier = Modifier.fillMaxWidth(),
                                    ) {
                                        if (state.isUploadingFile) {
                                            CircularProgressIndicator(
                                                modifier = Modifier.size(18.dp),
                                                strokeWidth = 2.dp,
                                            )
                                        } else {
                                            Text("Fayl yuklash")
                                        }
                                    }
                                    if (state.uploadError != null) {
                                        Text(
                                            text = state.uploadError.toString(),
                                            style = MaterialTheme.typography.bodySmall,
                                            color = HokimiyatColors.semantic.danger,
                                        )
                                    }
                                }
                                // Creator action: Submit
                                if (item.canSubmit) {
                                    Button(
                                        onClick = onSubmit,
                                        enabled = !state.isActioning,
                                        modifier = Modifier.fillMaxWidth(),
                                    ) {
                                        if (state.isActioning) {
                                            CircularProgressIndicator(
                                                modifier = Modifier.size(18.dp),
                                                strokeWidth = 2.dp,
                                                color = MaterialTheme.colorScheme.onPrimary,
                                            )
                                        } else {
                                            Text("Ko'rib chiqishga yuborish")
                                        }
                                    }
                                }
                                // Dept head actions: Decide
                                if (item.canDecide) {
                                    Row(
                                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    ) {
                                        OutlinedButton(
                                            onClick = {
                                                onShowDecidePanel(true)
                                            },
                                            enabled = !state.isActioning,
                                            modifier = Modifier.weight(1f),
                                        ) {
                                            Text("Rad etish")
                                        }
                                        Button(
                                            onClick = { onDecide("approved") },
                                            enabled = !state.isActioning,
                                            modifier = Modifier.weight(1f),
                                        ) {
                                            Text("Tasdiqlash")
                                        }
                                    }
                                }
                                // Dept head actions: Share
                                if (item.canShare) {
                                    OutlinedButton(
                                        onClick = { onShowSharePanel(true) },
                                        enabled = !state.isActioning,
                                        modifier = Modifier.fillMaxWidth(),
                                    ) {
                                        Text("Ulashish")
                                    }
                                }
                                if (state.actionError != null) {
                                    Text(
                                        text = state.actionError.toString(),
                                        style = MaterialTheme.typography.bodySmall,
                                        color = HokimiyatColors.semantic.danger,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ─── Reject reason dialog ─────────────────────────────────────────────────
    if (state.showDecidePanel) {
        AlertDialog(
            onDismissRequest = { onShowDecidePanel(false) },
            title = { Text("Rad etish sababi") },
            text = {
                OutlinedTextField(
                    value = state.decideReason,
                    onValueChange = onDecideReasonChanged,
                    placeholder = { Text("Izohlang (ixtiyoriy)") },
                    modifier = Modifier.fillMaxWidth(),
                )
            },
            confirmButton = {
                Button(onClick = { onDecide("rejected") }) {
                    Text("Rad etish")
                }
            },
            dismissButton = {
                TextButton(onClick = { onShowDecidePanel(false) }) {
                    Text("Bekor")
                }
            },
        )
    }

    // ─── Share confirmation dialog ────────────────────────────────────────────
    if (state.showSharePanel) {
        AlertDialog(
            onDismissRequest = { onShowSharePanel(false) },
            title = { Text("Ulashish") },
            text = {
                Text("Tasdiqlangan tashabbus boshqa bo'limlar bilan o'qish uchun ulashiladi.")
            },
            confirmButton = {
                Button(onClick = onSubmitShare) { Text("Ulashish") }
            },
            dismissButton = {
                TextButton(onClick = { onShowSharePanel(false) }) { Text("Bekor") }
            },
        )
    }
}

@Composable
private fun InitiativeHeader(item: InitiativeDetailModel) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            text = item.title,
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = biasedWeight(FontWeight.Bold),
            color = MaterialTheme.colorScheme.onSurface,
        )
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val colors = initiativeStatusChipColors(item.status)
            Surface(
                color = colors.background,
                contentColor = colors.foreground,
                shape = RoundedCornerShape(50),
            ) {
                Text(
                    text = initiativeStatusLabel(item.status),
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = biasedWeight(FontWeight.Medium),
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                )
            }
            if (!item.creatorName.isNullOrBlank()) {
                Text(
                    text = item.creatorName,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun FilesSection(
    files: List<InitiativeFileDto>,
    downloadingFileId: String?,
    onDownload: (fileId: String, fileName: String) -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
            text = "Fayllar (${files.size})",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = biasedWeight(FontWeight.SemiBold),
        )
        files.forEach { file ->
            Surface(
                color = MaterialTheme.colorScheme.surfaceVariant,
                shape = scaledRadius(8.dp),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable {
                        if (downloadingFileId == null) {
                            onDownload(file.id, file.filename)
                        }
                    },
            ) {
                Row(
                    modifier = Modifier.padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        text = file.filename,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.weight(1f),
                        maxLines = 1,
                    )
                    if (downloadingFileId == file.id) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                        )
                    } else {
                        Icon(
                            imageVector = Icons.Outlined.Download,
                            contentDescription = "Yuklab olish",
                            modifier = Modifier.size(18.dp),
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        }
    }
}
