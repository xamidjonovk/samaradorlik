package uz.hokimiyat.feature.virtualoffice.ui

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.HourglassEmpty
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material.icons.outlined.Upload
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.i18n.R as I18nR

// Fixed swatches — overlay matches the dark tab bar and mic button palette.
private val OVERLAY_BG = Palette.Slate900
private val INDIGO_500 = Palette.Indigo500
private val ROSE_500 = Palette.Rose500

/**
 * Full-bleed Dialog overlay that appears when the user long-presses the center
 * nav button with `virtual_office:manage` permission.
 *
 * Lifecycle driven by [VoiceStage] from [VirtualOfficeUiState]:
 *
 *  - [VoiceStage.Recording]   — live mic pulse animation + stop button
 *  - [VoiceStage.Uploading]   — spinner with "Uploading" label
 *  - [VoiceStage.Processing]  — spinner with "Processing" label (STT + AI)
 *  - [VoiceStage.Done]        — generated task cards + dismiss button
 *  - [VoiceStage.Background]  — optimistic "processing in background" notice;
 *                               server likely created the task despite the
 *                               client-side timeout
 *  - [VoiceStage.Error]       — error message + dismiss button
 *  - [VoiceStage.Idle]        — overlay is not shown; caller must guard this
 *
 * [onStopRecording] is wired to [VirtualOfficeViewModel.stopRecording] —
 * no MediaRecorder logic is duplicated here.
 * [onDismiss] is wired to [VirtualOfficeViewModel.dismissVoiceOverlay].
 */
@Composable
fun VoiceCaptureOverlay(
    state: VirtualOfficeUiState,
    onStopRecording: () -> Unit,
    onDismiss: () -> Unit,
) {
    if (state.voiceStage == VoiceStage.Idle) return

    // BUG-7 fix: back-press must not silently no-op during active stages.
    // Set dismissOnBackPress = false while capture is in flight so the system
    // does not swallow the back event without calling onDismissRequest (which
    // itself is a no-op for active stages, making back look broken).
    // Done/Background/Error are dismissable — back-press correctly fires
    // onDismissRequest → onDismiss in those states.
    val captureInFlight = state.voiceStage in setOf(
        VoiceStage.Recording,
        VoiceStage.Uploading,
        VoiceStage.Processing,
    )

    Dialog(
        onDismissRequest = {
            // Guard against tap-outside (dismissOnClickOutside = false makes this
            // unreachable in practice, but kept as a safety net).
            if (!captureInFlight) onDismiss()
        },
        properties = DialogProperties(
            usePlatformDefaultWidth = false,
            // Allow back-press only when there is nothing in flight — during
            // active capture it is suppressed so the user cannot accidentally
            // discard a recording without an explicit stop/cancel action.
            dismissOnBackPress = !captureInFlight,
            dismissOnClickOutside = false,
        ),
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(OVERLAY_BG.copy(alpha = 0.96f)),
        ) {
            // Close button — hidden while capture is in flight
            if (!captureInFlight) {
                IconButton(
                    onClick = onDismiss,
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .statusBarsPadding()
                        .padding(8.dp),
                ) {
                    Icon(
                        imageVector = Icons.Outlined.Close,
                        contentDescription = stringResource(I18nR.string.common_go_back),
                        tint = Color.White,
                    )
                }
            }

            AnimatedContent(
                targetState = state.voiceStage,
                transitionSpec = { fadeIn(tween(200)) togetherWith fadeOut(tween(200)) },
                label = "voiceStageContent",
                modifier = Modifier
                    .fillMaxSize()
                    .statusBarsPadding()
                    .navigationBarsPadding()
                    .padding(horizontal = 24.dp),
            ) { stage ->
                when (stage) {
                    VoiceStage.Recording -> RecordingContent(onStop = onStopRecording)
                    VoiceStage.Uploading -> SpinnerContent(
                        label = stringResource(I18nR.string.vo_uploading),
                        icon = Icons.Outlined.Upload,
                    )
                    VoiceStage.Processing -> SpinnerContent(
                        label = stringResource(I18nR.string.vo_processing_ai),
                        icon = Icons.Outlined.HourglassEmpty,
                    )
                    VoiceStage.Done -> DoneContent(tasks = state.tasks, onDismiss = onDismiss)
                    VoiceStage.Background -> BackgroundContent(onDismiss = onDismiss)
                    VoiceStage.Error -> ErrorContent(
                        message = state.error?.message
                            ?: stringResource(I18nR.string.common_unexpected_error),
                        onDismiss = onDismiss,
                    )
                    VoiceStage.Idle -> {} // never reached; guarded by early-return above
                }
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Stage panels
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun RecordingContent(onStop: () -> Unit) {
    val infiniteTransition = rememberInfiniteTransition(label = "micPulse")
    val pulseScale by infiniteTransition.animateFloat(
        initialValue = 1f,
        targetValue = 1.25f,
        animationSpec = infiniteRepeatable(
            animation = tween(600),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "pulseScale",
    )

    Column(
        modifier = Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        // Pulsing mic circle
        Box(
            modifier = Modifier
                .size(120.dp)
                .scale(pulseScale)
                .background(ROSE_500.copy(alpha = 0.18f), CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            Surface(
                shape = CircleShape,
                color = ROSE_500,
                modifier = Modifier.size(80.dp),
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        imageVector = Icons.Outlined.Mic,
                        contentDescription = null,
                        tint = Color.White,
                        modifier = Modifier.size(36.dp),
                    )
                }
            }
        }

        Spacer(Modifier.height(24.dp))

        Text(
            text = stringResource(I18nR.string.vo_recording),
            style = MaterialTheme.typography.titleMedium,
            color = Color.White,
            fontWeight = FontWeight.SemiBold,
        )

        Spacer(Modifier.height(8.dp))

        Text(
            text = stringResource(I18nR.string.vo_recording_hint),
            style = MaterialTheme.typography.bodySmall,
            color = Palette.Slate300,
            textAlign = TextAlign.Center,
        )

        Spacer(Modifier.height(40.dp))

        // Stop button
        Surface(
            onClick = onStop,
            shape = CircleShape,
            color = Palette.Slate700,
            modifier = Modifier.size(56.dp),
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = Icons.Outlined.Stop,
                    contentDescription = stringResource(I18nR.string.vo_stop_recording),
                    tint = Color.White,
                    modifier = Modifier.size(24.dp),
                )
            }
        }

        Spacer(Modifier.height(8.dp))

        Text(
            text = stringResource(I18nR.string.vo_tap_to_stop),
            style = MaterialTheme.typography.labelSmall,
            color = Palette.Slate400,
        )
    }
}

@Composable
private fun SpinnerContent(
    label: String,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        CircularProgressIndicator(
            color = INDIGO_500,
            strokeWidth = 3.dp,
            modifier = Modifier.size(56.dp),
        )
        Spacer(Modifier.height(20.dp))
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = Palette.Slate400,
            modifier = Modifier.size(20.dp),
        )
        Spacer(Modifier.height(8.dp))
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            color = Palette.Slate300,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun DoneContent(tasks: List<GeneratedTask>, onDismiss: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Spacer(Modifier.height(48.dp))

        Icon(
            imageVector = Icons.Outlined.CheckCircle,
            contentDescription = null,
            tint = Palette.Emerald500,
            modifier = Modifier.size(48.dp),
        )

        Spacer(Modifier.height(12.dp))

        Text(
            text = stringResource(I18nR.string.vo_done_title),
            style = MaterialTheme.typography.titleMedium,
            color = Color.White,
            fontWeight = FontWeight.SemiBold,
        )

        if (tasks.isNotEmpty()) {
            Spacer(Modifier.height(4.dp))
            Text(
                text = stringResource(I18nR.string.vo_generated_tasks),
                style = MaterialTheme.typography.bodySmall,
                color = Palette.Slate300,
            )
        }

        Spacer(Modifier.height(16.dp))

        LazyColumn(
            modifier = Modifier.weight(1f),
            contentPadding = PaddingValues(bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (tasks.isEmpty()) {
                item {
                    Text(
                        text = stringResource(I18nR.string.vo_no_tasks_generated),
                        style = MaterialTheme.typography.bodySmall,
                        color = Palette.Slate400,
                        modifier = Modifier.fillMaxWidth(),
                        textAlign = TextAlign.Center,
                    )
                }
            } else {
                items(tasks, key = { it.id }) { task ->
                    OverlayTaskCard(task = task)
                }
            }
        }

        TextButton(onClick = onDismiss) {
            Text(
                text = stringResource(I18nR.string.common_confirm),
                color = INDIGO_500,
                fontWeight = FontWeight.SemiBold,
            )
        }

        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun BackgroundContent(onDismiss: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(
            imageVector = Icons.Outlined.HourglassEmpty,
            contentDescription = null,
            tint = Palette.Amber500,
            modifier = Modifier.size(48.dp),
        )

        Spacer(Modifier.height(16.dp))

        Text(
            text = stringResource(I18nR.string.vo_background_title),
            style = MaterialTheme.typography.titleMedium,
            color = Color.White,
            fontWeight = FontWeight.SemiBold,
            textAlign = TextAlign.Center,
        )

        Spacer(Modifier.height(8.dp))

        Text(
            text = stringResource(I18nR.string.vo_background_hint),
            style = MaterialTheme.typography.bodySmall,
            color = Palette.Slate300,
            textAlign = TextAlign.Center,
        )

        Spacer(Modifier.height(32.dp))

        TextButton(onClick = onDismiss) {
            Text(
                text = stringResource(I18nR.string.common_confirm),
                color = INDIGO_500,
                fontWeight = FontWeight.SemiBold,
            )
        }
    }
}

@Composable
private fun ErrorContent(message: String, onDismiss: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(
            imageVector = Icons.Outlined.ErrorOutline,
            contentDescription = null,
            tint = ROSE_500,
            modifier = Modifier.size(48.dp),
        )

        Spacer(Modifier.height(16.dp))

        Text(
            text = stringResource(I18nR.string.common_error),
            style = MaterialTheme.typography.titleMedium,
            color = Color.White,
            fontWeight = FontWeight.SemiBold,
        )

        Spacer(Modifier.height(8.dp))

        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            color = Palette.Slate300,
            textAlign = TextAlign.Center,
        )

        Spacer(Modifier.height(32.dp))

        TextButton(onClick = onDismiss) {
            Text(
                text = stringResource(I18nR.string.common_confirm),
                color = INDIGO_500,
                fontWeight = FontWeight.SemiBold,
            )
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Task card (styled for the dark overlay — distinct from the light-mode chat
// GeneratedTaskCard in VirtualOfficeScreen to avoid coupling the internal
// composable across files, while reusing the same GeneratedTask model)
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun OverlayTaskCard(task: GeneratedTask) {
    Surface(
        shape = RoundedCornerShape(12.dp),
        color = Palette.Slate800,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(
                text = task.title,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = FontWeight.SemiBold,
                color = Color.White,
                maxLines = 2,
            )
            if (!task.description.isNullOrBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = task.description,
                    style = MaterialTheme.typography.bodySmall,
                    color = Palette.Slate300,
                    maxLines = 3,
                )
            }
            Spacer(Modifier.height(6.dp))
            OverlayPriorityChip(priority = task.priority)
            if (!task.assigneeName.isNullOrBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = task.assigneeName,
                    style = MaterialTheme.typography.labelSmall,
                    color = Palette.Slate400,
                )
            }
        }
    }
}

@Composable
private fun OverlayPriorityChip(priority: String) {
    val (bg, text) = when (priority.lowercase()) {
        "high"   -> Palette.Rose700 to Color.White
        "medium" -> Palette.Amber700 to Color.White
        else     -> Palette.Emerald700 to Color.White
    }
    Surface(
        shape = RoundedCornerShape(6.dp),
        color = bg,
    ) {
        Text(
            text = priority.replaceFirstChar { it.uppercase() },
            style = MaterialTheme.typography.labelSmall,
            color = text,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
        )
    }
}
