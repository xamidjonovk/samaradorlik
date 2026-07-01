package uz.hokimiyat.feature.initiative.ui.create

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowBack
import androidx.compose.material.icons.outlined.AttachFile
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight

/**
 * Stateless Initiative create form.
 * Title (required, min 3 chars) + optional body + file picker.
 * File picker uses [onPickFiles] which wraps `rememberLauncherForActivityResult`.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun InitiativeCreateScreen(
    state: InitiativeCreateUiState,
    onBack: () -> Unit,
    onTitleChanged: (String) -> Unit,
    onBodyChanged: (String) -> Unit,
    onPickFiles: () -> Unit,
    onRemoveFile: (uri: String) -> Unit,
    onSubmit: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(modifier = Modifier.fillMaxSize().imePadding()) {
            TopAppBar(
                title = { Text("Yangi tashabbus", fontWeight = biasedWeight(FontWeight.SemiBold)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Outlined.ArrowBack, contentDescription = "Orqaga")
                    }
                },
            )
            Column(
                modifier = Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                OutlinedTextField(
                    value = state.title,
                    onValueChange = onTitleChanged,
                    label = { Text("Sarlavha *") },
                    isError = state.titleError != null,
                    supportingText = when (state.titleError) {
                        TitleError.TooShort -> {
                            { Text("Sarlavha kamida 3 ta belgidan iborat bo'lishi kerak") }
                        }
                        null -> null
                    },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = state.body,
                    onValueChange = onBodyChanged,
                    label = { Text("Tavsif (ixtiyoriy)") },
                    minLines = 4,
                    modifier = Modifier.fillMaxWidth(),
                )

                // ─── File picker section ──────────────────────────────────────
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        text = "Fayllar",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                    Spacer(Modifier.weight(1f))
                    TextButton(onClick = onPickFiles) {
                        Icon(
                            imageVector = Icons.Outlined.AttachFile,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Text("Fayl qo'shish")
                    }
                }
                if (!state.fileError.isNullOrBlank()) {
                    Text(
                        text = state.fileError,
                        style = MaterialTheme.typography.bodySmall,
                        color = HokimiyatColors.semantic.danger,
                    )
                }
                state.pendingFiles.forEach { file ->
                    Surface(
                        color = MaterialTheme.colorScheme.surfaceVariant,
                        shape = scaledRadius(8.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Row(
                            modifier = Modifier.padding(12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text(
                                text = file.name,
                                style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.weight(1f),
                                maxLines = 1,
                            )
                            if (state.uploadingFileUri == file.uri) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(16.dp),
                                    strokeWidth = 2.dp,
                                )
                            } else {
                                IconButton(
                                    onClick = { onRemoveFile(file.uri) },
                                    modifier = Modifier.size(24.dp),
                                ) {
                                    Icon(
                                        Icons.Outlined.Close,
                                        contentDescription = "O'chirish",
                                        modifier = Modifier.size(16.dp),
                                    )
                                }
                            }
                        }
                    }
                }

                val hint = "PDF ≤ 100 MB • Rasm ≤ 20 MB • Video ≤ 500 MB"
                Text(
                    text = hint,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )

                if (state.submitError != null) {
                    Text(
                        text = state.submitError.toString(),
                        style = MaterialTheme.typography.bodySmall,
                        color = HokimiyatColors.semantic.danger,
                    )
                }
            }

            // ─── Submit button ──────────────────────────────────────────────
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
            ) {
                Button(
                    onClick = onSubmit,
                    enabled = !state.isSubmitting,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (state.isSubmitting) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = MaterialTheme.colorScheme.onPrimary,
                        )
                    } else {
                        Text("Yaratish", fontWeight = biasedWeight(FontWeight.SemiBold))
                    }
                }
            }
        }
    }
}
