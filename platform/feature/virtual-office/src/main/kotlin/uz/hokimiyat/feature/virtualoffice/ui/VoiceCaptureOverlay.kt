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
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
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
import androidx.compose.material.icons.outlined.Remove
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
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import kotlin.math.roundToInt
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupProperties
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

    // Minimize/maximize: while the long-running upload/processing is in flight the
    // user can shrink the full-screen overlay to a small floating pill and keep
    // working. The upload coroutine lives in VirtualOfficeViewModel.viewModelScope,
    // so it keeps running regardless of overlay visibility. Minimize is pure UI
    // presentation state — it does not touch the capture lifecycle.
    var minimized by remember { mutableStateOf(false) }

    // Drag offset of the minimized pill, in pixels, relative to its BottomEnd
    // anchor. Hoisted here (not inside MinimizedPill) so a dragged position
    // survives an expand → minimize round-trip within the same capture session.
    var pillOffset by remember { mutableStateOf(Offset.Zero) }

    // Only Uploading/Processing are minimizable — Recording needs the live stop
    // control, and terminal stages (Done/Background/Error) must be acknowledged.
    val minimizable = state.voiceStage in setOf(
        VoiceStage.Uploading,
        VoiceStage.Processing,
    )

    // Auto-restore on terminal stages so a minimized user is shown the result
    // (generated tasks / background notice / error) instead of a stale pill.
    LaunchedEffect(state.voiceStage) {
        if (state.voiceStage !in setOf(VoiceStage.Uploading, VoiceStage.Processing)) {
            minimized = false
        }
    }

    if (minimized && minimizable) {
        MinimizedPill(
            offset = pillOffset,
            onDrag = { delta -> pillOffset += delta },
            onExpand = { minimized = false },
        )
        return
    }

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
            // Top-end action — minimize while upload/processing is in flight,
            // close otherwise. Recording stays modal (no minimize, no close).
            when {
                minimizable -> {
                    IconButton(
                        onClick = { minimized = true },
                        modifier = Modifier
                            .align(Alignment.TopEnd)
                            .statusBarsPadding()
                            .padding(8.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.Remove,
                            contentDescription = stringResource(I18nR.string.vo_minimize),
                            tint = Color.White,
                        )
                    }
                }
                !captureInFlight -> {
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
// Minimized pill — shown when the user shrinks the in-flight overlay. Icon-only:
// a live spinner signals work-in-progress and the expand glyph hints it is
// tappable to restore the full overlay.
//
// Rendered in a Popup (NOT a Dialog): a Dialog adds a modal scrim window that
// captures every touch across the screen — that is what blocked the UI behind
// the minimized state. A Popup with focusable=false adds no scrim and lets all
// touches outside the pill bounds pass straight through to the host screen, so
// the user can keep working while the upload runs. alignment = BottomEnd anchors
// it to the screen corner so it is always reachable; padding clears the nav bar.
//
// Draggable across the WHOLE screen: the Popup hosts a full-size Box so the pill
// has the entire canvas to roam — earlier the Popup wrapped the pill content, so
// the window was tiny and the pill could only shuffle around the bottom-end
// corner near the nav bar. [offset] is the drag delta in px from the BottomEnd
// anchor; the drag handler clamps it to the measured Box bounds so the pill can
// be moved anywhere on screen yet never dragged off the edge. Tap still expands.
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun MinimizedPill(
    offset: Offset,
    onDrag: (Offset) -> Unit,
    onExpand: () -> Unit,
) {
    Popup(
        // No alignment here — the inner Box owns the full screen and positions
        // the pill, so the Popup window must cover everything.
        properties = PopupProperties(focusable = false),
    ) {
        var boxSize by remember { mutableStateOf(IntOffset.Zero) }
        var pillSize by remember { mutableStateOf(IntOffset.Zero) }

        Box(
            modifier = Modifier
                .fillMaxSize()
                .onSizeChanged { boxSize = IntOffset(it.width, it.height) },
        ) {
            Surface(
                onClick = onExpand,
                shape = CircleShape,
                color = OVERLAY_BG,
                shadowElevation = 6.dp,
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .onSizeChanged { pillSize = IntOffset(it.width, it.height) }
                    .offset { IntOffset(offset.x.roundToInt(), offset.y.roundToInt()) }
                    .pointerInput(boxSize, pillSize) {
                        detectDragGestures { change, dragAmount ->
                            change.consume()
                            // BottomEnd anchor: negative X = left, negative Y = up.
                            // Clamp so the pill stays fully on-screen.
                            val minX = -(boxSize.x - pillSize.x).toFloat().coerceAtLeast(0f)
                            val minY = -(boxSize.y - pillSize.y).toFloat().coerceAtLeast(0f)
                            val next = offset + dragAmount
                            onDrag(
                                Offset(
                                    next.x.coerceIn(minX, 0f) - offset.x,
                                    next.y.coerceIn(minY, 0f) - offset.y,
                                ),
                            )
                        }
                    }
                    .navigationBarsPadding()
                    .padding(16.dp),
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    CircularProgressIndicator(
                        color = INDIGO_500,
                        strokeWidth = 2.dp,
                        modifier = Modifier.size(20.dp),
                    )
                    Icon(
                        imageVector = Icons.Outlined.Mic,
                        contentDescription = stringResource(I18nR.string.vo_expand),
                        tint = Color.White,
                        modifier = Modifier.size(18.dp),
                    )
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
