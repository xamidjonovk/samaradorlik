package uz.hokimiyat.feature.virtualoffice.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Mic
import androidx.compose.material.icons.outlined.Send
import androidx.compose.material.icons.outlined.Stop
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.core.i18n.R as I18nR

// Bubble colour constants — fixed swatches so the chat looks the same in
// both light and dark themes.
private val OWN_BUBBLE_COLOR   = Palette.Indigo500
private val AGENT_BUBBLE_COLOR = Palette.Slate200
private val OWN_TEXT_COLOR     = Color.White
private val AGENT_TEXT_COLOR   = Palette.Slate900

/**
 * Stateless Virtual Office screen.
 *
 * Renders a Telegram-style chat thread at the top, a generated-tasks
 * section below the messages, and a persistent bottom input row with a
 * mic push-to-record button, a text field, and a send button.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VirtualOfficeScreen(
    state: VirtualOfficeUiState,
    canManage: Boolean,
    onBack: () -> Unit,
    onChatDraftChanged: (String) -> Unit,
    onSendChat: () -> Unit,
    onStartRecording: () -> Unit,
    onStopRecording: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val listState = rememberLazyListState()

    // Scroll to bottom whenever the message list grows.
    LaunchedEffect(state.messages.size) {
        if (state.messages.isNotEmpty()) {
            listState.animateScrollToItem(state.messages.size - 1)
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .imePadding(),
    ) {
        TopAppBar(
            title = {
                Text(
                    text = stringResource(I18nR.string.nav_virtual_office),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            },
            navigationIcon = {
                IconButton(onClick = onBack) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Outlined.ArrowBack,
                        contentDescription = stringResource(I18nR.string.common_go_back),
                    )
                }
            },
        )

        // ─── Chat + tasks list ───────────────────────────────────────────────
        LazyColumn(
            state = listState,
            modifier = Modifier.weight(1f),
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            if (state.messages.isEmpty() && !state.isSending) {
                item {
                    EmptyHint()
                }
            }

            items(items = state.messages, key = { it.key }) { message ->
                MessageBubble(message = message)
            }

            if (state.isSending) {
                item {
                    TypingIndicator()
                }
            }

            if (state.tasks.isNotEmpty()) {
                item {
                    Spacer(Modifier.height(8.dp))
                    HorizontalDivider()
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = stringResource(I18nR.string.vo_generated_tasks),
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                        modifier = Modifier.padding(horizontal = 4.dp),
                    )
                    Spacer(Modifier.height(4.dp))
                }
                items(items = state.tasks, key = { it.id }) { task ->
                    GeneratedTaskCard(task = task)
                    Spacer(Modifier.height(6.dp))
                }
            }

            if (state.error != null) {
                item {
                    ErrorBanner(message = state.error.userMessage()
                        ?: stringResource(I18nR.string.common_unexpected_error))
                }
            }
        }

        // ─── Bottom input row ────────────────────────────────────────────────
        // `virtual_office:manage` gates task creation. View-only callers get a
        // read-only notice instead of the mic/chat composer, matching the
        // backend, which 403s the audio/chat session endpoints without it.
        if (canManage) {
            BottomInputRow(
                draft = state.chatDraft,
                isSending = state.isSending,
                isRecording = state.isRecording,
                onDraftChanged = onChatDraftChanged,
                onSend = onSendChat,
                onMicClick = if (state.isRecording) onStopRecording else onStartRecording,
            )
        } else {
            ViewOnlyNotice()
        }
    }
}

@Composable
private fun ViewOnlyNotice(modifier: Modifier = Modifier) {
    Surface(
        tonalElevation = 3.dp,
        modifier = modifier
            .fillMaxWidth()
            .windowInsetsPadding(WindowInsets.navigationBars)
            .padding(bottom = 84.dp),
    ) {
        Text(
            text = stringResource(I18nR.string.vo_view_only_notice),
            style = MaterialTheme.typography.bodySmall,
            color = Palette.InkMuted,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 14.dp),
        )
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Message bubble
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun MessageBubble(message: ChatMessage) {
    val isOwn = message.side == BubbleSide.Own
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (isOwn) Arrangement.End else Arrangement.Start,
    ) {
        Column(
            horizontalAlignment = if (isOwn) Alignment.End else Alignment.Start,
            modifier = Modifier.widthIn(max = 280.dp),
        ) {
            if (!isOwn) {
                Text(
                    text = message.name,
                    style = MaterialTheme.typography.labelSmall,
                    color = Palette.InkMuted,
                    modifier = Modifier.padding(start = 4.dp, bottom = 2.dp),
                )
            }
            Surface(
                shape = RoundedCornerShape(
                    topStart = if (isOwn) 16.dp else 4.dp,
                    topEnd = if (isOwn) 4.dp else 16.dp,
                    bottomStart = 16.dp,
                    bottomEnd = 16.dp,
                ),
                color = if (isOwn) OWN_BUBBLE_COLOR else AGENT_BUBBLE_COLOR,
            ) {
                Text(
                    text = message.text,
                    style = MaterialTheme.typography.bodyMedium,
                    color = if (isOwn) OWN_TEXT_COLOR else AGENT_TEXT_COLOR,
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                )
            }
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Generated task card
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun GeneratedTaskCard(task: GeneratedTask) {
    Card(
        shape = scaledRadius(12.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Text(
                text = task.title,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (!task.description.isNullOrBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = task.description,
                    style = MaterialTheme.typography.bodySmall,
                    color = Palette.InkMuted,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.height(6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                PriorityChip(priority = task.priority)
                if (!task.assigneeName.isNullOrBlank()) {
                    Text(
                        text = task.assigneeName,
                        style = MaterialTheme.typography.labelSmall,
                        color = Palette.InkMuted,
                    )
                }
                if (!task.deadline.isNullOrBlank()) {
                    Text(
                        text = task.deadline,
                        style = MaterialTheme.typography.labelSmall,
                        color = Palette.InkFaint,
                    )
                }
            }
        }
    }
}

@Composable
private fun PriorityChip(priority: String) {
    val (bg, text) = when (priority.lowercase()) {
        "high"   -> Palette.Rose100 to Palette.Rose700
        "medium" -> Palette.Amber100 to Palette.Amber700
        else     -> Palette.Emerald100 to Palette.Emerald700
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

// ─────────────────────────────────────────────────────────────────────────────
// Bottom input row
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun BottomInputRow(
    draft: String,
    isSending: Boolean,
    isRecording: Boolean,
    onDraftChanged: (String) -> Unit,
    onSend: () -> Unit,
    onMicClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    // The floating tab bar sits above the system navigation bar and adds
    // another 84 dp of visual height (60 dp bar + 12 dp padding on each
    // vertical side).  Add that as an explicit bottom offset so the input row
    // is never hidden beneath the tab bar.  windowInsetsPadding still handles
    // the raw navigation-bar inset; the extra 84 dp stacks on top of it.
    Surface(
        tonalElevation = 3.dp,
        modifier = modifier
            .fillMaxWidth()
            .windowInsetsPadding(WindowInsets.navigationBars)
            .padding(bottom = 84.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 8.dp),
            verticalAlignment = Alignment.Bottom,
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            // Mic button — pulses red while recording
            MicButton(
                isRecording = isRecording,
                enabled = !isSending,
                onClick = onMicClick,
            )

            OutlinedTextField(
                value = draft,
                onValueChange = onDraftChanged,
                placeholder = {
                    Text(
                        text = stringResource(I18nR.string.vo_chat_placeholder),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                },
                modifier = Modifier.weight(1f),
                maxLines = 4,
                keyboardOptions = KeyboardOptions(
                    capitalization = KeyboardCapitalization.Sentences,
                    imeAction = ImeAction.Send,
                ),
                keyboardActions = KeyboardActions(onSend = { onSend() }),
                shape = scaledRadius(20.dp),
            )

            // Send button
            IconButton(
                onClick = onSend,
                enabled = draft.isNotBlank() && !isSending && !isRecording,
            ) {
                if (isSending) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(20.dp),
                        strokeWidth = 2.dp,
                    )
                } else {
                    Icon(
                        imageVector = Icons.Outlined.Send,
                        contentDescription = stringResource(I18nR.string.vo_send),
                        tint = if (draft.isNotBlank()) Palette.Indigo500
                        else Palette.Slate400,
                    )
                }
            }
        }
    }
}

@Composable
private fun MicButton(
    isRecording: Boolean,
    enabled: Boolean,
    onClick: () -> Unit,
) {
    val infiniteTransition = rememberInfiniteTransition(label = "micPulse")
    val scale by infiniteTransition.animateFloat(
        initialValue = 1f,
        targetValue = if (isRecording) 1.18f else 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 500),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "micScale",
    )
    val tint by animateColorAsState(
        targetValue = if (isRecording) Palette.Rose500 else Palette.Indigo500,
        animationSpec = tween(200),
        label = "micTint",
    )

    IconButton(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier.scale(scale),
    ) {
        Icon(
            imageVector = if (isRecording) Icons.Outlined.Stop else Icons.Outlined.Mic,
            contentDescription = if (isRecording) {
                stringResource(I18nR.string.vo_stop_recording)
            } else {
                stringResource(I18nR.string.vo_start_recording)
            },
            tint = tint,
            modifier = Modifier.size(28.dp),
        )
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// Auxiliary composables
// ─────────────────────────────────────────────────────────────────────────────

@Composable
private fun EmptyHint() {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 48.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Icon(
                imageVector = Icons.Outlined.Mic,
                contentDescription = null,
                tint = Palette.Slate300,
                modifier = Modifier.size(48.dp),
            )
            Spacer(Modifier.height(12.dp))
            Text(
                text = stringResource(I18nR.string.vo_empty_hint),
                style = MaterialTheme.typography.bodyMedium,
                color = Palette.InkMuted,
            )
        }
    }
}

@Composable
private fun TypingIndicator() {
    Row(
        horizontalArrangement = Arrangement.Start,
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 4.dp),
    ) {
        Surface(
            shape = RoundedCornerShape(topStart = 4.dp, topEnd = 16.dp, bottomStart = 16.dp, bottomEnd = 16.dp),
            color = AGENT_BUBBLE_COLOR,
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                repeat(3) { index ->
                    val infiniteTransition = rememberInfiniteTransition(label = "dot$index")
                    val alpha by infiniteTransition.animateFloat(
                        initialValue = 0.3f,
                        targetValue = 1f,
                        animationSpec = infiniteRepeatable(
                            animation = tween(durationMillis = 400, delayMillis = index * 130),
                            repeatMode = RepeatMode.Reverse,
                        ),
                        label = "dotAlpha$index",
                    )
                    Box(
                        modifier = Modifier
                            .size(6.dp)
                            .background(
                                color = AGENT_TEXT_COLOR.copy(alpha = alpha),
                                shape = CircleShape,
                            ),
                    )
                }
            }
        }
    }
}

@Composable
private fun ErrorBanner(message: String) {
    Surface(
        shape = scaledRadius(8.dp),
        color = Palette.Rose100,
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            color = Palette.Rose700,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
        )
    }
}
