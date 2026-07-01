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
import androidx.compose.foundation.layout.width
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import kotlin.math.roundToInt
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupPositionProvider
import androidx.compose.ui.window.PopupProperties
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.i18n.R as I18nR

// Voicely voice overlay swatches. The capture screen (M3) uses a radial purple
// night backdrop, a gradient mic bloom, and a rose stop control.
private val OVERLAY_BG = Palette.DarkBg     // #0D0B1F — spinner/terminal panels
private val ACCENT = Palette.Accent         // #7C5CFC — spinner, links
private val ACCENT_LIGHT = Palette.AccentLight // #B58BFF — "TINGLAYAPMAN" label
private val ROSE_500 = Palette.StatBlok     // #FB7185 — errors
private val STOP_ROSE = Palette.Rose600     // #FB4E6D — stop button

// Radial-gradient stops for the recording backdrop (design: 2A1F55 → 140F30 →
// 0B0820, centered ~30% down).
private val RADIAL_INNER = Color(0xFF2A1F55)
private val RADIAL_MID   = Color(0xFF140F30)
private val RADIAL_OUTER = Color(0xFF0B0820)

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
    // The Popup content is sized to WRAP the pill only — the popup window itself
    // stays pill-sized so touches anywhere else on screen reach the host app
    // (a full-screen popup window swallowed every touch, freezing the UI). Full
    // drag range is achieved by moving the window via a custom position provider
    // rather than by an offset inside a full-screen box.
    val positionProvider = remember(offset) {
        object : PopupPositionProvider {
            override fun calculatePosition(
                anchorBounds: androidx.compose.ui.unit.IntRect,
                windowSize: androidx.compose.ui.unit.IntSize,
                layoutDirection: androidx.compose.ui.unit.LayoutDirection,
                popupContentSize: androidx.compose.ui.unit.IntSize,
            ): IntOffset {
                // Home = bottom-end corner; drag offset shifts from there and is
                // clamped so the pill never leaves the screen.
                val baseX = windowSize.width - popupContentSize.width
                val baseY = windowSize.height - popupContentSize.height
                val x = (baseX + offset.x.roundToInt()).coerceIn(0, baseX.coerceAtLeast(0))
                val y = (baseY + offset.y.roundToInt()).coerceIn(0, baseY.coerceAtLeast(0))
                return IntOffset(x, y)
            }
        }
    }

    Popup(
        popupPositionProvider = positionProvider,
        properties = PopupProperties(focusable = false),
    ) {
        Surface(
            onClick = onExpand,
            shape = CircleShape,
            color = OVERLAY_BG,
            shadowElevation = 6.dp,
            modifier = Modifier
                .pointerInput(Unit) {
                    detectDragGestures { change, dragAmount ->
                        change.consume()
                        onDrag(dragAmount)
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
                    color = ACCENT,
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

// ─────────────────────────────────────────────────────────────────────────────
// Stage panels
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun RecordingContent(onStop: () -> Unit) {
    // Voicely M3: radial purple night backdrop, a 150dp gradient mic that emits
    // an expanding pulse ring (design's `micpulse` box-shadow), an animated
    // waveform, live transcript, and a close/stop/expand control row.
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.radialGradient(
                    0.0f to RADIAL_INNER,
                    0.55f to RADIAL_MID,
                    1.0f to RADIAL_OUTER,
                    center = Offset(0.5f, 0.3f) * 2000f,
                    radius = 1400f,
                ),
            ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 26.dp, vertical = 40.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.SpaceBetween,
        ) {
            // ── Status header: pulsing rose dot + label + timer ──────────────
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(7.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(8.dp)
                            .background(ROSE_500, CircleShape),
                    )
                    Text(
                        text = stringResource(I18nR.string.vo_recording).uppercase(),
                        style = MaterialTheme.typography.labelSmall,
                        color = ACCENT_LIGHT,
                        fontWeight = biasedWeight(FontWeight.Bold),
                    )
                }
            }

            // ── Mic bloom + waveform + transcript ─────────────────────────────
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                MicBloom()
                Spacer(Modifier.height(34.dp))
                Waveform()
                Spacer(Modifier.height(30.dp))
                Text(
                    text = stringResource(I18nR.string.vo_recording_hint),
                    style = MaterialTheme.typography.bodyMedium,
                    color = Color(0xFFD6CFF5),
                    textAlign = TextAlign.Center,
                )
            }

            // ── Controls: close · stop · expand ───────────────────────────────
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(26.dp),
            ) {
                GhostControl(icon = Icons.Outlined.Close, description = null)
                // Primary stop — rose, 76dp, with a soft rose halo.
                Box(
                    modifier = Modifier
                        .size(76.dp)
                        .background(STOP_ROSE.copy(alpha = 0.18f), CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Surface(
                        onClick = onStop,
                        shape = CircleShape,
                        color = STOP_ROSE,
                        modifier = Modifier.size(72.dp),
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(
                                imageVector = Icons.Outlined.Stop,
                                contentDescription = stringResource(I18nR.string.vo_stop_recording),
                                tint = Color.White,
                                modifier = Modifier.size(34.dp),
                            )
                        }
                    }
                }
                GhostControl(icon = Icons.Outlined.Mic, description = null)
            }
        }
    }
}

/**
 * 150dp gradient mic disc with an expanding pulse ring, reproducing the design's
 * `micpulse` keyframe (a box-shadow that grows to 26px and fades over 2s).
 */
@Composable
private fun MicBloom() {
    val transition = rememberInfiniteTransition(label = "micPulse")
    val ringProgress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(animation = tween(2000)),
        label = "ringProgress",
    )
    Box(contentAlignment = Alignment.Center) {
        // Expanding, fading ring (0 → 26dp beyond the 150dp disc).
        Box(
            modifier = Modifier
                .size(150.dp + (52.dp * ringProgress))
                .background(
                    ACCENT.copy(alpha = 0.5f * (1f - ringProgress)),
                    CircleShape,
                ),
        )
        Box(
            modifier = Modifier
                .size(150.dp)
                .clip(CircleShape)
                .background(
                    Brush.radialGradient(
                        colors = listOf(Palette.AccentLight, Palette.Accent, Palette.DeepIndigo),
                        center = Offset(0.4f, 0.35f) * 150f,
                        radius = 150f,
                    ),
                ),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Outlined.Mic,
                contentDescription = null,
                tint = Color.White,
                modifier = Modifier.size(64.dp),
            )
        }
    }
}

/** Animated 10-bar waveform, matching the design's purple bar cluster. */
@Composable
private fun Waveform() {
    val transition = rememberInfiniteTransition(label = "waveform")
    // Base heights (fraction of 40dp) from the design's 10 bars.
    val bases = listOf(.30f, .65f, .95f, .50f, .80f, .38f, .70f, .55f, .88f, .42f)
    val tints = listOf(
        Color(0xFF8B7BE0), Palette.AccentLight, Palette.AccentSoft, Palette.AccentLight,
        Palette.AccentSoft, Color(0xFF8B7BE0), Palette.AccentLight, Palette.AccentSoft,
        Palette.AccentLight, Color(0xFF8B7BE0),
    )
    Row(
        horizontalArrangement = Arrangement.spacedBy(4.dp),
        verticalAlignment = Alignment.Bottom,
        modifier = Modifier.height(40.dp),
    ) {
        bases.forEachIndexed { i, base ->
            val h by transition.animateFloat(
                initialValue = base,
                targetValue = (base * 0.55f).coerceAtLeast(0.15f),
                animationSpec = infiniteRepeatable(
                    animation = tween(420 + i * 40),
                    repeatMode = RepeatMode.Reverse,
                ),
                label = "bar$i",
            )
            Box(
                modifier = Modifier
                    .width(5.dp)
                    .height(40.dp * h)
                    .clip(scaledRadius(4.dp))
                    .background(tints[i]),
            )
        }
    }
}

/** 56dp translucent circular control (close / expand) flanking the stop button. */
@Composable
private fun GhostControl(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    description: String?,
) {
    Box(
        modifier = Modifier
            .size(56.dp)
            .background(Color.White.copy(alpha = 0.08f), CircleShape),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = description,
            tint = Palette.DarkTextMid,
            modifier = Modifier.size(26.dp),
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
            color = ACCENT,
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
            fontWeight = biasedWeight(FontWeight.SemiBold),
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
                color = ACCENT,
                fontWeight = biasedWeight(FontWeight.SemiBold),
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
            fontWeight = biasedWeight(FontWeight.SemiBold),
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
                color = ACCENT,
                fontWeight = biasedWeight(FontWeight.SemiBold),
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
            fontWeight = biasedWeight(FontWeight.SemiBold),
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
                color = ACCENT,
                fontWeight = biasedWeight(FontWeight.SemiBold),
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
        shape = scaledRadius(12.dp),
        color = Palette.Slate800,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(
                text = task.title,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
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
        shape = scaledRadius(6.dp),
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
