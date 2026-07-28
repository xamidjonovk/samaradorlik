package uz.hokimiyat.feature.tasks.ui.detail

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.Send
import androidx.compose.material.icons.outlined.AccountTree
import androidx.compose.material.icons.outlined.AddComment
import androidx.compose.material.icons.outlined.Block
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.material.icons.outlined.Cancel
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Forum
import androidx.compose.material.icons.outlined.Group
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material.icons.outlined.PauseCircleOutline
import androidx.compose.material.icons.outlined.RunningWithErrors
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.Sell
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import uz.hokimiyat.core.designsystem.component.DeadlineLabel
import uz.hokimiyat.core.designsystem.component.DeadlineUnit
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.Palette
import uz.hokimiyat.core.designsystem.theme.VoicelyBrush
import uz.hokimiyat.core.designsystem.theme.WeightRole
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.designsystem.theme.customBorder
import uz.hokimiyat.core.designsystem.theme.roleWeight
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.ui.list.approvalDecisionColors
import uz.hokimiyat.feature.tasks.ui.list.approvalDecisionLabel
import uz.hokimiyat.feature.tasks.ui.list.flagChipColors
import uz.hokimiyat.feature.tasks.ui.list.flagLabel
import uz.hokimiyat.feature.tasks.ui.list.notifyChipColors
import uz.hokimiyat.feature.tasks.ui.list.notifyLabel
import uz.hokimiyat.feature.tasks.ui.list.priorityLabel
import uz.hokimiyat.feature.tasks.ui.list.priorityStripeColor
import uz.hokimiyat.feature.tasks.ui.list.statusChipColors
import uz.hokimiyat.feature.tasks.ui.list.statusLabel
import uz.hokimiyat.feature.tasks.ui.list.typeLabel
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless task detail — Voicely M2 (`Mobile.dc.html#m-detail-dark`) 1:1.
 * Single scroll surface, no app bar / tabs: ghost back + overflow icons,
 * status-pill row, 22sp title, "Muddat to'xtatilgan" gradient blocker card,
 * Muddat/Ustuvorlik tile pair, TAVSIF + IJROCHILAR sections, gradient
 * send-for-review CTA with the square block (cancel) action, then an inline
 * IZOHLAR thread whose composer reveals a slide-down submit on focus.
 *
 * Everything the previous tabbed screen did is retained and restyled:
 * rejection banner, ancestor chain, sub-task tree + create CTA, tags,
 * overdue reason, executor responses (+ descendant groups + composer),
 * reason-gated transitions, attachments, comment paging, timestamps.
 */
@Composable
fun TaskDetailScreen(
    state: TaskDetailUiState,
    onBack: () -> Unit,
    onRefresh: () -> Unit,
    onTransitionRequested: (TaskStatus) -> Unit,
    onReasonChanged: (String) -> Unit,
    onTransitionCancel: () -> Unit,
    onTransitionSubmit: () -> Unit,
    onResponseCommentChanged: (String) -> Unit = {},
    onResponseFilesPicked: (List<Uri>) -> Unit = {},
    onResponseFileRemoved: (String) -> Unit = {},
    onResponseSubmit: () -> Unit = {},
    onCreateSubtask: () -> Unit = {},
    onAttachmentClicked: (TaskResponseFileModel) -> Unit = {},
    onReanalyzeResponse: (String) -> Unit = {},
    reanalyzingResponseIds: Set<String> = emptySet(),
    onCommentDraftChanged: (String) -> Unit = {},
    onCommentSubmit: () -> Unit = {},
    onLoadOlderComments: () -> Unit = {},
    onCommentsTabActivated: () -> Unit = {},
    onSelfComplete: () -> Unit = {},
    onApprove: () -> Unit = {},
    onRejectRequested: () -> Unit = {},
    onRejectReasonChanged: (String) -> Unit = {},
    onRejectCancel: () -> Unit = {},
    onRejectSubmit: () -> Unit = {},
    onRemovalRequested: () -> Unit = {},
    onRemovalReasonChanged: (String) -> Unit = {},
    onRemovalCancel: () -> Unit = {},
    onRemovalSubmit: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    // Comments render inline now (no Izohlar tab) — the thread is visible the
    // moment the body is, so mark it seen whenever the newest timestamp moves.
    LaunchedEffect(state.lastCommentAt, state.task?.id) {
        if (state.task != null) onCommentsTabActivated()
    }

    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            TopIconRow(
                isRefreshing = state.isRefreshing,
                onBack = onBack,
                onRefresh = onRefresh,
            )

            when {
                state.isLoading -> {
                    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator()
                    }
                }
                state.task == null -> {
                    val fallback = stringResource(I18nR.string.common_unexpected_error)
                    NotFoundOrError(
                        message = state.error?.userMessage() ?: fallback,
                        onRetry = onRefresh,
                    )
                }
                else -> DetailBody(
                    state = state,
                    onAttachmentClicked = onAttachmentClicked,
                    onReanalyzeResponse = onReanalyzeResponse,
                    reanalyzingResponseIds = reanalyzingResponseIds,
                    onTransitionRequested = onTransitionRequested,
                    onReasonChanged = onReasonChanged,
                    onTransitionCancel = onTransitionCancel,
                    onTransitionSubmit = onTransitionSubmit,
                    onResponseCommentChanged = onResponseCommentChanged,
                    onResponseFilesPicked = onResponseFilesPicked,
                    onResponseFileRemoved = onResponseFileRemoved,
                    onResponseSubmit = onResponseSubmit,
                    onCreateSubtask = onCreateSubtask,
                    onCommentDraftChanged = onCommentDraftChanged,
                    onCommentSubmit = onCommentSubmit,
                    onLoadOlderComments = onLoadOlderComments,
                    onSelfComplete = onSelfComplete,
                    onApprove = onApprove,
                    onRejectRequested = onRejectRequested,
                    onRejectReasonChanged = onRejectReasonChanged,
                    onRejectCancel = onRejectCancel,
                    onRejectSubmit = onRejectSubmit,
                    onRemovalRequested = onRemovalRequested,
                    onRemovalReasonChanged = onRemovalReasonChanged,
                    onRemovalCancel = onRemovalCancel,
                    onRemovalSubmit = onRemovalSubmit,
                )
            }
        }
    }
}

/** M2 top row — ghost back arrow left, overflow (refresh menu) right. */
@Composable
private fun TopIconRow(
    isRefreshing: Boolean,
    onBack: () -> Unit,
    onRefresh: () -> Unit,
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 10.dp, vertical = 2.dp),
    ) {
        IconButton(onClick = onBack) {
            Icon(
                imageVector = Icons.AutoMirrored.Outlined.ArrowBack,
                contentDescription = stringResource(I18nR.string.common_go_back),
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(26.dp),
            )
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (isRefreshing) {
                CircularProgressIndicator(
                    strokeWidth = 2.dp,
                    modifier = Modifier
                        .padding(end = 8.dp)
                        .size(18.dp),
                )
            }
            Box {
                var menuOpen by remember { mutableStateOf(false) }
                IconButton(onClick = { menuOpen = true }) {
                    Icon(
                        imageVector = Icons.Outlined.MoreHoriz,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.size(24.dp),
                    )
                }
                DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                    DropdownMenuItem(
                        text = { Text(stringResource(I18nR.string.tasks_detail_refresh)) },
                        onClick = {
                            menuOpen = false
                            onRefresh()
                        },
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DetailBody(
    state: TaskDetailUiState,
    onAttachmentClicked: (TaskResponseFileModel) -> Unit,
    onReanalyzeResponse: (String) -> Unit,
    reanalyzingResponseIds: Set<String>,
    onTransitionRequested: (TaskStatus) -> Unit,
    onReasonChanged: (String) -> Unit,
    onTransitionCancel: () -> Unit,
    onTransitionSubmit: () -> Unit,
    onResponseCommentChanged: (String) -> Unit,
    onResponseFilesPicked: (List<Uri>) -> Unit,
    onResponseFileRemoved: (String) -> Unit,
    onResponseSubmit: () -> Unit,
    onCreateSubtask: () -> Unit,
    onCommentDraftChanged: (String) -> Unit,
    onCommentSubmit: () -> Unit,
    onLoadOlderComments: () -> Unit,
    onSelfComplete: () -> Unit,
    onApprove: () -> Unit,
    onRejectRequested: () -> Unit,
    onRejectReasonChanged: (String) -> Unit,
    onRejectCancel: () -> Unit,
    onRejectSubmit: () -> Unit,
    onRemovalRequested: () -> Unit,
    onRemovalReasonChanged: (String) -> Unit,
    onRemovalCancel: () -> Unit,
    onRemovalSubmit: () -> Unit,
) {
    val task = state.task ?: return
    val scroll = rememberScrollState()
    Column(
        modifier = Modifier
            .fillMaxSize()
            .imePadding()
            .verticalScroll(scroll)
            .padding(horizontal = 22.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (state.error != null) {
            val fallback = stringResource(I18nR.string.common_unexpected_error)
            ErrorBanner(message = state.error.userMessage() ?: fallback)
        }

        // Status + sub-state pills — M2 leaves priority to the Ustuvorlik tile.
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            val statusColors = statusChipColors(task.status)
            Pill(
                text = statusLabel(task.status),
                background = statusColors.background,
                foreground = statusColors.foreground,
            )
            task.flags.forEach { flag ->
                val colors = flagChipColors(flag)
                Pill(text = flagLabel(flag), background = colors.background, foreground = colors.foreground)
            }
            if (task.activeBlockerCount > 0 && TaskFlag.Blocked !in task.flags) {
                val sem = HokimiyatColors.semantic
                Pill(
                    text = stringResource(I18nR.string.tasks_detail_blocker_count)
                        .replace("{count}", task.activeBlockerCount.toString()),
                    background = sem.dangerContainer,
                    foreground = sem.danger,
                )
            }
            // Web-parity: task type as an outline badge (TYPE_LABEL).
            OutlinePill(text = typeLabel(task.type))
        }

        // Web-parity: locked-dependency banner (isLocked → status == Locked).
        if (task.status == TaskStatus.Locked) {
            LockedCard()
        }

        Text(
            text = task.title,
            style = MaterialTheme.typography.headlineSmall.copy(
                fontSize = 22.sp,
                lineHeight = 28.sp,
                letterSpacing = (-0.6).sp,
            ),
            fontWeight = roleWeight(WeightRole.Headers),
            color = MaterialTheme.colorScheme.onSurface,
        )

        if (state.lastRejection != null) {
            // projects-l350: persistent rejection banner so creator + every
            // assignee in the chain can see why the task was sent back, even
            // after status drops to in_progress for the resubmit cycle.
            RejectionCard(rejection = state.lastRejection, task = task)
        }

        if (task.activeBlockerCount > 0 || TaskFlag.Blocked in task.flags) {
            BlockerPauseCard(blockerCount = task.activeBlockerCount)
        }

        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.weight(1f)) { DeadlineTile(deadline = task.deadline, isOverdue = task.isOverdue()) }
            Box(Modifier.weight(1f)) { PriorityTile(priority = task.priority) }
        }

        if (state.ancestors.isNotEmpty()) {
            SectionHeader(title = "Ota topshiriq zanjiri", icon = Icons.Outlined.AccountTree)
            PanelCard {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    state.ancestors.forEachIndexed { idx, anc ->
                        Text(
                            text = "${idx + 1}. ${anc.title} · ${anc.status.wire}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        }

        if (task.description != null) {
            SectionHeader(
                title = stringResource(I18nR.string.tasks_detail_description),
                icon = Icons.Outlined.Description,
            )
            Text(
                text = task.description,
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 13.5.sp, lineHeight = 21.sp),
                fontWeight = roleWeight(WeightRole.Context),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        if (task.overdueReason != null) {
            SectionHeader(
                title = stringResource(I18nR.string.tasks_detail_overdue_reason),
                icon = Icons.Outlined.RunningWithErrors,
            )
            val sem = HokimiyatColors.semantic
            Surface(
                color = sem.dangerContainer,
                contentColor = sem.danger,
                shape = scaledRadius(14.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    text = task.overdueReason,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                )
            }
        }

        // samaradorlik-a4g: cancellation reason card — web TaskDrawer parity.
        // Only when the task was actually cancelled and a reason is present.
        if (task.status == TaskStatus.Cancelled && task.cancellationReason != null) {
            SectionHeader(
                title = stringResource(I18nR.string.tasks_detail_cancellation_reason),
                icon = Icons.Outlined.Cancel,
            )
            val sem = HokimiyatColors.semantic
            Surface(
                color = sem.dangerContainer,
                contentColor = sem.danger,
                shape = scaledRadius(14.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    text = task.cancellationReason,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                )
            }
        }

        if (task.tags.isNotEmpty()) {
            SectionHeader(
                title = stringResource(I18nR.string.tasks_detail_tags),
                icon = Icons.Outlined.Sell,
            )
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                task.tags.forEach { tag ->
                    Pill(
                        text = tag,
                        background = MaterialTheme.colorScheme.surfaceVariant,
                        foreground = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }

        if (state.children.isNotEmpty()) {
            SectionHeader(title = "Sub-topshiriqlar (${state.children.size})", icon = Icons.Outlined.AccountTree)
            PanelCard {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    state.children.forEach { c ->
                        val prefix = if (c.depth == 0) "•" else "└"
                        Text(
                            text = "$prefix ${c.title} · ${c.status.wire}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(start = (c.depth * 16).dp),
                        )
                    }
                }
            }
        }

        if (state.canCreateSubtask) {
            CreateSubtaskCard(onClick = onCreateSubtask)
        }

        SectionHeader(
            title = stringResource(I18nR.string.tasks_detail_assignees)
                .replace("{count}", task.assignees.size.toString()),
            icon = Icons.Outlined.Group,
        )
        if (task.assignees.isEmpty()) {
            Text(
                text = stringResource(I18nR.string.tasks_detail_tile_people_empty),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                task.assignees.forEach { a -> AssigneeRow(assignee = a) }
            }
        }

        // Web-parity: approval chain — latest round's L0 row as the active
        // "Tasdiqlovchi" decision. Loaded only when status === in_review.
        if (state.approvals.isNotEmpty()) {
            SectionHeader(
                title = stringResource(I18nR.string.tasks_detail_approvers),
                icon = Icons.Outlined.Group,
            )
            ApproverCard(approvals = state.approvals, task = task)
        }

        // projects-q7t9.3: chronological list of executor responses on this
        // task. Visible to anyone reading the task; composer below is gated.
        if (state.responses.isNotEmpty()) {
            SectionHeader(title = "Ijro javoblari (${state.responses.size})", icon = Icons.Outlined.Forum)
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                state.responses.forEach { r ->
                    ResponseRow(
                        response = r,
                        authorLabel = r.authorFullName,
                        onAttachmentClicked = onAttachmentClicked,
                        downloadingAttachmentKey = state.downloadingAttachmentKey,
                        canReanalyze = state.viewerIsCreator,
                        reanalyzing = reanalyzingResponseIds.contains(r.id),
                        onReanalyze = { onReanalyzeResponse(r.id) },
                    )
                }
            }
        }

        // projects-xehn: aggregated TaskResponses from descendant sub-tasks,
        // grouped per sub-task so the creator-chain reviewer scans them
        // without drilling per node. Hidden when caller is outside the chain.
        if (state.descendantResponseGroups.isNotEmpty()) {
            val totalCount = state.descendantResponseGroups.sumOf { it.items.size }
            SectionHeader(
                title = stringResource(I18nR.string.tasks_detail_descendant_responses)
                    .replace("{count}", totalCount.toString()),
                icon = Icons.Outlined.Forum,
            )
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                state.descendantResponseGroups.forEach { group ->
                    DescendantResponseGroupCard(
                        group = group,
                        onAttachmentClicked = onAttachmentClicked,
                        downloadingAttachmentKey = state.downloadingAttachmentKey,
                    )
                }
            }
        }

        if (state.canSubmitResponse) {
            SectionHeader(title = "Javob qo'shish", icon = Icons.Outlined.AddComment)
            ResponseComposer(
                draft = state.responseDraft,
                onCommentChanged = onResponseCommentChanged,
                onFilesPicked = onResponseFilesPicked,
                onFileRemoved = onResponseFileRemoved,
                onSubmit = onResponseSubmit,
            )
            if (state.responseDraft.error != null) {
                val fallback = stringResource(I18nR.string.common_unexpected_error)
                ErrorBanner(message = state.responseDraft.error.userMessage() ?: fallback)
            }
        }

        // Web-parity: the action zone covers generic transitions, the
        // executor self-complete CTA (TASK_FLOW.md §5), and the creator
        // approve/reject decision (§4). Header shows if any of these apply.
        val hasActions = task.allowedTransitions.isNotEmpty() ||
            state.canSelfComplete ||
            (state.task.status == TaskStatus.InProgress &&
                task.assignees.any { it.userId == state.viewerId }) ||
            state.canApproveReject ||
            state.canRequestRemoval
        if (hasActions) {
            SectionHeader(title = "Harakatlar", icon = Icons.Outlined.Bolt)
            Spacer(Modifier.height(6.dp))

            // Executor "Men bajardim" + send-to-review gate (§5).
            val viewerIsExecutor = task.assignees.any { it.userId == state.viewerId }
            if (task.status == TaskStatus.InProgress && viewerIsExecutor) {
                if (state.canSelfComplete) {
                    SecondaryActionButton(
                        text = stringResource(I18nR.string.tasks_detail_self_complete),
                        onClick = onSelfComplete,
                    )
                }
                if (!state.allExecutorsDone) {
                    Text(
                        text = stringResource(I18nR.string.tasks_detail_awaiting_executors),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            // Creator approve / reject on an in_review task (§4).
            if (state.canApproveReject) {
                if (state.rejectReason != null) {
                    RejectReasonForm(
                        reason = state.rejectReason,
                        isSubmitting = state.approvalSubmitting,
                        onReasonChanged = onRejectReasonChanged,
                        onCancel = onRejectCancel,
                        onSubmit = onRejectSubmit,
                    )
                } else {
                    ApproveRejectActions(
                        isSubmitting = state.approvalSubmitting,
                        onApprove = onApprove,
                        onReject = onRejectRequested,
                    )
                }
                if (state.approvalError != null) {
                    val fallback = stringResource(I18nR.string.common_unexpected_error)
                    ErrorBanner(message = state.approvalError.userMessage() ?: fallback)
                }
            }

            if (task.allowedTransitions.isNotEmpty()) {
                if (state.transition?.needsReason == true) {
                    ReasonForm(
                        transition = state.transition,
                        onReasonChanged = onReasonChanged,
                        onCancel = onTransitionCancel,
                        onSubmit = onTransitionSubmit,
                    )
                } else {
                    TransitionActions(
                        statuses = task.allowedTransitions,
                        isSubmitting = state.transition?.isSubmitting == true,
                        onClick = onTransitionRequested,
                    )
                }
                if (state.transitionError != null) {
                    val fallback = stringResource(I18nR.string.common_unexpected_error)
                    ErrorBanner(message = state.transitionError.userMessage() ?: fallback)
                }
            }

            // samaradorlik-y03: executor removal request (TASK_FLOW.md §8) —
            // web-parity "Olib tashlashni so'rash" for non-creator assignees.
            if (state.canRequestRemoval) {
                if (state.removalRequested) {
                    Surface(
                        color = HokimiyatColors.semantic.successContainer,
                        contentColor = HokimiyatColors.semantic.success,
                        shape = scaledRadius(14.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(
                            text = stringResource(I18nR.string.tasks_detail_removal_requested),
                            style = MaterialTheme.typography.bodySmall,
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                        )
                    }
                } else if (state.removalReason != null) {
                    RejectReasonForm(
                        reason = state.removalReason,
                        isSubmitting = state.removalSubmitting,
                        onReasonChanged = onRemovalReasonChanged,
                        onCancel = onRemovalCancel,
                        onSubmit = onRemovalSubmit,
                        title = stringResource(I18nR.string.tasks_detail_removal_reason),
                        submitLabel = stringResource(I18nR.string.tasks_detail_removal_submit),
                    )
                } else {
                    SecondaryActionButton(
                        text = stringResource(I18nR.string.tasks_detail_removal_request),
                        onClick = onRemovalRequested,
                    )
                }
                if (state.removalError != null) {
                    val fallback = stringResource(I18nR.string.common_unexpected_error)
                    ErrorBanner(message = state.removalError.userMessage() ?: fallback)
                }
            }
        }

        HorizontalDivider(
            color = MaterialTheme.colorScheme.outlineVariant,
            thickness = 1.dp,
            modifier = Modifier.padding(top = 12.dp),
        )

        // ───────────────────────── IZOHLAR (inline thread) ─────────────────────
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.padding(top = 8.dp),
        ) {
            SectionHeader(
                title = stringResource(I18nR.string.tasks_detail_comments),
                icon = Icons.Outlined.Forum,
                topPadding = 0.dp,
            )
            CountBadge(count = state.commentTotal)
        }

        if (state.canPostComment) {
            CommentComposerM2(
                draft = state.commentDraft,
                viewerInitial = task.assignees
                    .firstOrNull { it.userId == state.viewerId }
                    ?.initial ?: "•",
                viewerSeed = state.viewerId ?: "viewer",
                onChange = onCommentDraftChanged,
                onSubmit = onCommentSubmit,
            )
        }

        if (state.commentsError != null) {
            val fallback = stringResource(I18nR.string.common_unexpected_error)
            ErrorBanner(message = state.commentsError.userMessage() ?: fallback)
        }

        if (state.comments.size < state.commentTotal) {
            LoadOlderButton(
                remaining = state.commentTotal - state.comments.size,
                onClick = onLoadOlderComments,
            )
        }

        if (state.comments.isEmpty()) {
            Text(
                text = "Izohlar yo'q. Birinchi bo'lib yozing.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(vertical = 6.dp),
            )
        } else {
            Column(
                verticalArrangement = Arrangement.spacedBy(14.dp),
                modifier = Modifier.padding(top = 4.dp),
            ) {
                state.comments.forEach { c ->
                    CommentBubble(
                        comment = c,
                        isMine = state.viewerId != null && c.authorId == state.viewerId,
                    )
                }
            }
        }

        TimestampFooter(task = task)
        Spacer(Modifier.height(84.dp))
    }
}

/**
 * M2 uppercase section label — 12sp/700, faint ink, slight tracking
 * (`TAVSIF`, `IJROCHILAR`, `IZOHLAR`). To match the web task drawer each
 * header carries a leading Material icon (same glyphs as the web `MSIcon`s):
 * description / schedule / group / sell / forum / bolt / account_tree.
 */
@Composable
private fun SectionHeader(
    title: String,
    icon: ImageVector? = null,
    topPadding: androidx.compose.ui.unit.Dp = 10.dp,
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        modifier = Modifier.padding(top = topPadding),
    ) {
        if (icon != null) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(15.dp),
            )
        }
        Text(
            text = title.uppercase(),
            style = MaterialTheme.typography.labelMedium.copy(letterSpacing = 0.3.sp),
            fontWeight = roleWeight(WeightRole.Titles),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** Purple count badge next to the IZOHLAR header. */
@Composable
private fun CountBadge(count: Int) {
    val dark = isSystemInDarkTheme()
    Surface(
        color = if (dark) Color(0x297C5CFC) else Palette.Indigo100,
        contentColor = if (dark) Palette.AccentLight else Palette.Accent,
        shape = RoundedCornerShape(50),
        modifier = Modifier.padding(top = 8.dp),
    ) {
        Text(
            text = count.toString(),
            style = MaterialTheme.typography.labelSmall,
            fontWeight = roleWeight(WeightRole.Badges),
            modifier = Modifier.padding(horizontal = 9.dp, vertical = 2.dp),
        )
    }
}

/**
 * M2 "Muddat to'xtatilgan" card — 135° dark-violet gradient panel with a
 * pause-icon tile. The design's pause metadata (blocker kind + elapsed pause)
 * isn't exposed by the API, so the subline carries the active blocker count.
 */
@Composable
private fun BlockerPauseCard(blockerCount: Int) {
    val dark = isSystemInDarkTheme()
    val gradient = if (dark) {
        Brush.linearGradient(listOf(Color(0xFF2A2140), Color(0xFF1E1A38)))
    } else {
        Brush.linearGradient(listOf(Color(0xFFF3ECFF), Color(0xFFFFFFFF)))
    }
    val borderColor = if (dark) Color(0xFF3A2E5A) else Palette.Indigo200
    val tileBg = if (dark) Color(0x33A78BFA) else Palette.Violet100
    val iconTint = if (dark) Palette.AccentSoft else Palette.Accent
    val shape = scaledRadius(18.dp)
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        modifier = Modifier
            .fillMaxWidth()
            .clip(shape)
            .background(gradient)
            .border(1.dp, borderColor, shape)
            .padding(16.dp),
    ) {
        Box(
            modifier = Modifier
                .size(46.dp)
                .clip(scaledRadius(14.dp))
                .background(tileBg),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Outlined.PauseCircleOutline,
                contentDescription = null,
                tint = iconTint,
                modifier = Modifier.size(26.dp),
            )
        }
        Column {
            Text(
                text = stringResource(I18nR.string.tasks_detail_deadline_paused),
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 14.sp),
                fontWeight = roleWeight(WeightRole.Titles),
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                text = stringResource(I18nR.string.tasks_detail_blocker_count)
                    .replace("{count}", blockerCount.toString()),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(top = 2.dp),
            )
        }
    }
}

/** projects-l350 rejection banner, restyled to the M2 panel language. */
@Composable
private fun RejectionCard(rejection: TaskRejectionModel, task: TaskDetailModel) {
    val sem = HokimiyatColors.semantic
    val approverName = task.assignees
        .firstOrNull { it.userId == rejection.approverId }
        ?.fullName
        ?: rejection.approverId.take(8)
    Surface(
        color = sem.dangerContainer,
        shape = scaledRadius(16.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(
                text = "Rad etildi (R${rejection.round}) · $approverName",
                style = MaterialTheme.typography.labelMedium,
                fontWeight = roleWeight(WeightRole.Titles),
                color = sem.danger,
            )
            if (!rejection.reason.isNullOrBlank()) {
                Text(
                    text = rejection.reason,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurface,
                )
            }
        }
    }
}

/** M2 info tile — flat card, 11sp label over a 14sp/700 value. */
@Composable
private fun InfoTile(
    label: String,
    value: String,
    valueColor: Color,
    extra: (@Composable () -> Unit)? = null,
) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(16.dp),
        shadowElevation = 0.dp,
        tonalElevation = 0.dp,
        border = customBorder(),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                text = value,
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 14.sp),
                fontWeight = roleWeight(WeightRole.Titles),
                color = valueColor,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(top = 4.dp),
            )
            extra?.invoke()
        }
    }
}

@Composable
private fun DeadlineTile(deadline: Instant?, isOverdue: Boolean) {
    val sem = HokimiyatColors.semantic
    val dueSoon = deadline != null &&
        !isOverdue &&
        Duration.between(Instant.now(), deadline) < Duration.ofHours(24)
    val valueColor = when {
        deadline == null -> MaterialTheme.colorScheme.onSurfaceVariant
        isOverdue || dueSoon -> sem.danger
        else -> MaterialTheme.colorScheme.onSurface
    }
    InfoTile(
        label = stringResource(I18nR.string.tasks_detail_tile_deadline),
        value = deadline?.let { formatDeadlineShort(it) }
            ?: stringResource(I18nR.string.tasks_detail_tile_no_deadline),
        valueColor = valueColor,
        extra = if (deadline != null) {
            {
                val (countdown, unit) = formatCountdown(deadline)
                val template = if (isOverdue) {
                    stringResource(I18nR.string.tasks_detail_countdown_past)
                } else {
                    stringResource(I18nR.string.tasks_detail_countdown_left)
                }
                Spacer(Modifier.height(4.dp))
                DeadlineLabel(
                    text = template.replace("{value}", countdown),
                    unit = unit,
                    textStyle = MaterialTheme.typography.labelSmall,
                    fontWeight = roleWeight(WeightRole.Times),
                )
            }
        } else {
            null
        },
    )
}

@Composable
private fun PriorityTile(priority: TaskPriority) {
    InfoTile(
        label = stringResource(I18nR.string.tasks_detail_tile_priority),
        value = priorityLabel(priority),
        valueColor = priorityStripeColor(priority),
    )
}

/**
 * M2 action row — gradient primary CTA (first forward transition; "Ko'rikka
 * yuborish" for review) + the 52dp square block button when cancellation is
 * allowed. Any further transitions render as chips beneath so no state move
 * is lost relative to the old TransitionRow.
 */
@Composable
private fun TransitionActions(
    statuses: List<TaskStatus>,
    isSubmitting: Boolean,
    onClick: (TaskStatus) -> Unit,
) {
    val primary = statuses.firstOrNull { it != TaskStatus.Cancelled }
    val canCancel = TaskStatus.Cancelled in statuses
    val extras = statuses.filter { it != primary && it != TaskStatus.Cancelled }

    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (primary != null) {
                val label = if (primary == TaskStatus.InReview) {
                    stringResource(I18nR.string.tasks_detail_send_review)
                } else {
                    "→ ${statusLabel(primary)}"
                }
                Box(
                    contentAlignment = Alignment.Center,
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 52.dp)
                        .clip(scaledRadius(16.dp))
                        .background(VoicelyBrush.accent())
                        .clickable(enabled = !isSubmitting) { onClick(primary) },
                ) {
                    if (isSubmitting) {
                        CircularProgressIndicator(
                            strokeWidth = 2.dp,
                            color = Color.White,
                            modifier = Modifier.size(20.dp),
                        )
                    } else {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.bodyMedium.copy(fontSize = 14.sp),
                            fontWeight = roleWeight(WeightRole.Titles),
                            color = Color.White,
                        )
                    }
                }
            }
            if (canCancel) {
                Surface(
                    color = MaterialTheme.colorScheme.surface,
                    shape = scaledRadius(16.dp),
                    border = customBorder() ?: BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                    modifier = Modifier
                        .size(52.dp)
                        .clip(scaledRadius(16.dp))
                        .clickable(enabled = !isSubmitting) { onClick(TaskStatus.Cancelled) },
                ) {
                    Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                        Icon(
                            imageVector = Icons.Outlined.Block,
                            contentDescription = statusLabel(TaskStatus.Cancelled),
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(24.dp),
                        )
                    }
                }
            }
        }
        if (extras.isNotEmpty()) {
            @OptIn(ExperimentalLayoutApi::class)
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                extras.forEach { status ->
                    val colors = statusChipColors(status)
                    Surface(
                        color = colors.background,
                        contentColor = colors.foreground,
                        shape = scaledRadius(14.dp),
                        modifier = Modifier
                            .heightIn(min = 44.dp)
                            .clickable(enabled = !isSubmitting) { onClick(status) },
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
                        ) {
                            Text(
                                text = "→ ${statusLabel(status)}",
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = biasedWeight(FontWeight.SemiBold),
                            )
                        }
                    }
                }
            }
        }
    }
}

/**
 * M2 comment composer — viewer avatar + rounded field; a gradient
 * send-button slides down from beneath the field while it's focused or
 * holds text (mirrors the design's padding-bottom + opacity transition).
 */
@Composable
private fun CommentComposerM2(
    draft: CommentDraft,
    viewerInitial: String,
    viewerSeed: String,
    onChange: (String) -> Unit,
    onSubmit: () -> Unit,
) {
    var focused by remember { mutableStateOf(false) }
    val expanded = focused || draft.content.isNotBlank()
    val revealPad by animateDpAsState(
        targetValue = if (expanded) 56.dp else 0.dp,
        animationSpec = tween(durationMillis = 340),
        label = "commentReveal",
    )
    val btnAlpha by animateFloatAsState(
        targetValue = if (expanded) 1f else 0f,
        animationSpec = tween(durationMillis = 280),
        label = "commentSubmitAlpha",
    )
    val canSubmit = draft.content.trim().isNotEmpty() && !draft.isSubmitting

    Column {
        Row(verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            GradientAvatar(seed = viewerSeed, initial = viewerInitial, size = 34.dp)
            Box(modifier = Modifier.weight(1f)) {
                Column {
                    OutlinedTextField(
                        value = draft.content,
                        onValueChange = onChange,
                        placeholder = {
                            Text(
                                text = stringResource(I18nR.string.tasks_detail_comment_placeholder),
                                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 13.5.sp),
                            )
                        },
                        textStyle = MaterialTheme.typography.bodyMedium.copy(fontSize = 13.5.sp),
                        shape = scaledRadius(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedContainerColor = MaterialTheme.colorScheme.surface,
                            unfocusedContainerColor = MaterialTheme.colorScheme.surface,
                            focusedBorderColor = MaterialTheme.colorScheme.primary,
                            unfocusedBorderColor = MaterialTheme.colorScheme.outlineVariant,
                        ),
                        modifier = Modifier
                            .fillMaxWidth()
                            .onFocusChanged { focused = it.isFocused },
                    )
                    Spacer(Modifier.height(revealPad))
                }
                if (btnAlpha > 0.01f) {
                    Box(
                        contentAlignment = Alignment.Center,
                        modifier = Modifier
                            .align(Alignment.BottomStart)
                            .fillMaxWidth()
                            .height(46.dp)
                            .alpha(btnAlpha)
                            .clip(scaledRadius(14.dp))
                            .background(VoicelyBrush.accent())
                            .clickable(enabled = canSubmit, onClick = onSubmit),
                    ) {
                        if (draft.isSubmitting) {
                            CircularProgressIndicator(
                                strokeWidth = 2.dp,
                                color = Color.White,
                                modifier = Modifier.size(18.dp),
                            )
                        } else {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Icon(
                                    imageVector = Icons.AutoMirrored.Outlined.Send,
                                    contentDescription = null,
                                    tint = Color.White,
                                    modifier = Modifier.size(18.dp),
                                )
                                Text(
                                    text = stringResource(I18nR.string.common_submit),
                                    style = MaterialTheme.typography.bodyMedium.copy(fontSize = 13.5.sp),
                                    fontWeight = roleWeight(WeightRole.Titles),
                                    color = Color.White,
                                )
                            }
                        }
                    }
                }
            }
        }
        if (draft.error != null) {
            val fallback = stringResource(I18nR.string.common_unexpected_error)
            Spacer(Modifier.height(8.dp))
            ErrorBanner(message = draft.error.userMessage() ?: fallback)
        }
    }
}

@Composable
private fun LoadOlderButton(remaining: Int, onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        contentColor = MaterialTheme.colorScheme.primary,
        shape = scaledRadius(14.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 40.dp)
            .clickable(onClick = onClick),
    ) {
        Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
            Text(
                text = "Eskilarni ko'rish ($remaining)",
                style = MaterialTheme.typography.labelMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
        }
    }
}

/**
 * M2 comment row — gradient avatar + speech bubble (sharp top-left corner),
 * author/relative-time header, 13sp body. Own messages keep a purple-tinted
 * bubble so the viewer still spots them (function preserved from the tabbed
 * thread, all rows left-aligned per the design).
 */
@Composable
private fun CommentBubble(comment: TaskCommentModel, isMine: Boolean) {
    val isPending = comment.id.startsWith("tmp-")
    val initial = comment.authorFullName.firstOrNull()?.uppercaseChar()?.toString() ?: "?"
    val dark = isSystemInDarkTheme()
    val bubbleColor = when {
        isMine && dark -> Color(0x297C5CFC)
        isMine -> Palette.Indigo100
        else -> MaterialTheme.colorScheme.surface
    }
    Row(
        verticalAlignment = Alignment.Top,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier
            .fillMaxWidth()
            .alpha(if (isPending) 0.6f else 1f),
    ) {
        GradientAvatar(seed = comment.authorId, initial = initial, size = 34.dp)
        Surface(
            color = bubbleColor,
            shape = scaledRadius(topStart = 6.dp, topEnd = 16.dp, bottomStart = 16.dp, bottomEnd = 16.dp),
            modifier = Modifier.weight(1f),
        ) {
            Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp)) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = comment.authorFullName,
                        style = MaterialTheme.typography.labelMedium.copy(fontSize = 12.5.sp),
                        fontWeight = roleWeight(WeightRole.Titles),
                        color = MaterialTheme.colorScheme.onSurface,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f, fill = false),
                    )
                    Text(
                        text = formatRelativeTime(comment.createdAt),
                        style = MaterialTheme.typography.labelSmall.copy(fontSize = 10.5.sp),
                        fontWeight = roleWeight(WeightRole.Times),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(start = 8.dp),
                    )
                }
                Text(
                    text = comment.content,
                    style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 5.dp),
                )
            }
        }
    }
}

/** Deterministic Voicely gradient avatar (same seed → same gradient everywhere). */
@Composable
private fun GradientAvatar(seed: String, initial: String, size: androidx.compose.ui.unit.Dp) {
    Box(
        modifier = Modifier
            .size(size)
            .clip(CircleShape)
            .background(VoicelyBrush.avatar(seed)),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = initial,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = roleWeight(WeightRole.Badges),
            color = Color.White,
        )
    }
}

/**
 * projects-l34g — entry point to spawn a sub-task under the current task.
 * Visible only when [TaskDetailUiState.canCreateSubtask] is true.
 */
@Composable
private fun CreateSubtaskCard(onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        contentColor = MaterialTheme.colorScheme.primary,
        shape = scaledRadius(14.dp),
        border = customBorder() ?: BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 44.dp)
            .clickable(onClick = onClick),
    ) {
        Box(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = stringResource(I18nR.string.tasks_detail_create_subtask),
                style = MaterialTheme.typography.labelLarge,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
        }
    }
}

/** Flat hairline-bordered panel (Voicely card, no drop shadow), full width of the body. */
@Composable
private fun PanelCard(content: @Composable () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(16.dp),
        shadowElevation = 0.dp,
        tonalElevation = 0.dp,
        border = customBorder(),
        modifier = Modifier.fillMaxWidth(),
    ) {
        content()
    }
}

/**
 * M2 assignee row — flat card, 32dp gradient avatar, 13sp/700 name with the
 * responsible marker as an accent "· Mas'ul" suffix, email as the meta line.
 */
@Composable
private fun AssigneeRow(assignee: TaskDetailAssignee) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(14.dp),
        shadowElevation = 0.dp,
        tonalElevation = 0.dp,
        border = customBorder(),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
        ) {
            GradientAvatar(seed = assignee.userId, initial = assignee.initial, size = 32.dp)
            Column(modifier = Modifier.weight(1f)) {
                val accent = if (isSystemInDarkTheme()) Palette.AccentLight else Palette.Accent
                Text(
                    text = buildAnnotatedString {
                        append(assignee.fullName)
                        if (assignee.isResponsible) {
                            withStyle(SpanStyle(color = accent)) {
                                append(" · ")
                                append(stringResource(I18nR.string.tasks_detail_responsible))
                            }
                        }
                    },
                    style = MaterialTheme.typography.bodyMedium.copy(fontSize = 13.sp),
                    fontWeight = roleWeight(WeightRole.Titles),
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = assignee.email,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                // Web-parity: per-assignee FCM delivery outcome line.
                val notifyText = notifyLabel(assignee.notificationOutcome).let { base ->
                    assignee.notificationSkipReason
                        ?.takeIf { it.isNotBlank() }
                        ?.let { "$base ($it)" } ?: base
                }
                Text(
                    text = stringResource(I18nR.string.tasks_detail_notify_label)
                        .replace("{value}", notifyText),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            // Web-parity: notification outcome + per-executor status badges.
            val notifyColors = notifyChipColors(assignee.notificationOutcome)
            Pill(
                text = notifyLabel(assignee.notificationOutcome),
                background = notifyColors.background,
                foreground = notifyColors.foreground,
            )
            val statusColors = statusChipColors(assignee.status)
            Pill(
                text = statusLabel(assignee.status),
                background = statusColors.background,
                foreground = statusColors.foreground,
            )
        }
    }
}

@Composable
private fun ReasonForm(
    transition: PendingTransition,
    onReasonChanged: (String) -> Unit,
    onCancel: () -> Unit,
    onSubmit: () -> Unit,
) {
    val canSubmit = transition.reason.trim().length >= REASON_MIN_LEN && !transition.isSubmitting
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            text = stringResource(I18nR.string.tasks_detail_overdue_reason_required),
            style = MaterialTheme.typography.labelMedium,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        OutlinedTextField(
            value = transition.reason,
            onValueChange = onReasonChanged,
            placeholder = { Text(stringResource(I18nR.string.tasks_detail_overdue_reason_placeholder)) },
            shape = scaledRadius(14.dp),
            minLines = 3,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 96.dp),
        )
        Row(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Surface(
                color = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.onSurface,
                shape = scaledRadius(14.dp),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 48.dp)
                    .clickable(enabled = !transition.isSubmitting, onClick = onCancel),
            ) {
                Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                    Text(
                        text = stringResource(I18nR.string.common_cancel),
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                }
            }
            val sem = HokimiyatColors.semantic
            val confirmBg = if (canSubmit) sem.danger else sem.dangerContainer
            val confirmFg = if (canSubmit) Color.White else sem.danger
            Surface(
                color = confirmBg,
                contentColor = confirmFg,
                shape = scaledRadius(14.dp),
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 48.dp)
                    .clickable(enabled = canSubmit, onClick = onSubmit),
            ) {
                Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                    if (transition.isSubmitting) {
                        CircularProgressIndicator(
                            strokeWidth = 2.dp,
                            color = confirmFg,
                            modifier = Modifier.size(20.dp),
                        )
                    } else {
                        Text(
                            text = stringResource(I18nR.string.common_confirm),
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = biasedWeight(FontWeight.SemiBold),
                        )
                    }
                }
            }
        }
    }
}

/**
 * projects-q7t9.3 — executor work-response composer. Visible only when task
 * is IN_PROGRESS and viewer is an assignee. Files are uploaded sequentially
 * when the user submits; the response is created in a single round trip
 * after every upload succeeds. Submit gated: requires non-empty comment OR
 * at least one queued/uploaded file.
 */
@Composable
private fun ResponseComposer(
    draft: ResponseDraft,
    onCommentChanged: (String) -> Unit,
    onFilesPicked: (List<Uri>) -> Unit,
    onFileRemoved: (String) -> Unit,
    onSubmit: () -> Unit,
) {
    val hasContent = draft.comment.isNotBlank() ||
        draft.pendingFiles.isNotEmpty() ||
        draft.uploadedAttachmentIds.isNotEmpty()
    val canSubmit = hasContent && !draft.isSubmitting
    val picker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.GetMultipleContents(),
    ) { uris -> if (uris.isNotEmpty()) onFilesPicked(uris) }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(
            value = draft.comment,
            onValueChange = onCommentChanged,
            placeholder = { Text("Bajarilgan ish bo'yicha izoh (ixtiyoriy)") },
            shape = scaledRadius(14.dp),
            minLines = 3,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 96.dp),
        )

        Surface(
            color = MaterialTheme.colorScheme.surface,
            contentColor = MaterialTheme.colorScheme.onSurface,
            shape = scaledRadius(14.dp),
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 44.dp)
                .clickable(enabled = !draft.isSubmitting) { picker.launch("*/*") },
        ) {
            Box(
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                contentAlignment = Alignment.CenterStart,
            ) {
                Text(
                    text = "Fayl qo'shish",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                )
            }
        }

        if (draft.pendingFiles.isNotEmpty() || draft.uploadedAttachmentIds.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                draft.uploadedAttachmentIds.forEach { id ->
                    AttachmentRow(
                        label = "Yuklandi · ${id.take(8)}",
                        sublabel = null,
                        onRemove = null,
                    )
                }
                draft.pendingFiles.forEach { file ->
                    AttachmentRow(
                        label = file.name,
                        sublabel = formatBytes(file.sizeBytes),
                        onRemove = if (draft.isSubmitting) null else {
                            { onFileRemoved(file.uri) }
                        },
                    )
                }
            }
        }

        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp)
                .clip(scaledRadius(14.dp))
                .background(
                    if (canSubmit) VoicelyBrush.accent()
                    else VoicelyBrush.diagonal135(
                        MaterialTheme.colorScheme.surfaceVariant,
                        MaterialTheme.colorScheme.surfaceVariant,
                    ),
                )
                .clickable(enabled = canSubmit, onClick = onSubmit),
        ) {
            if (draft.isSubmitting) {
                CircularProgressIndicator(
                    strokeWidth = 2.dp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.size(20.dp),
                )
            } else {
                Text(
                    text = stringResource(I18nR.string.common_submit),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    color = if (canSubmit) Color.White else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

// projects-xehn: one collapsible per descendant sub-task. Default collapsed
// so the reviewer scans the list of contributing sub-tasks first, then
// drills into the comments + attachments they care about.
@Composable
private fun DescendantResponseGroupCard(
    group: DescendantResponseGroup,
    onAttachmentClicked: (TaskResponseFileModel) -> Unit = {},
    downloadingAttachmentKey: String? = null,
) {
    var open by remember(group.subTaskId) { mutableStateOf(false) }
    Surface(
        color = MaterialTheme.colorScheme.surfaceVariant,
        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        shape = scaledRadius(14.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { open = !open }
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = if (open) "▾" else "▸",
                    style = MaterialTheme.typography.labelMedium,
                )
                Text(
                    text = group.subTaskTitle,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    text = stringResource(I18nR.string.tasks_detail_descendant_response_depth)
                        .replace("{depth}", group.depth.toString()),
                    style = MaterialTheme.typography.labelSmall,
                )
                Text(
                    text = group.items.size.toString(),
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                )
            }
            if (open) {
                Column(
                    modifier = Modifier.padding(
                        start = 12.dp, end = 12.dp, bottom = 10.dp,
                    ),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    group.items.forEach { r ->
                        ResponseRow(
                            response = r,
                            authorLabel = r.authorFullName,
                            onAttachmentClicked = onAttachmentClicked,
                            downloadingAttachmentKey = downloadingAttachmentKey,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ResponseRow(
    response: TaskResponseModel,
    authorLabel: String,
    onAttachmentClicked: (TaskResponseFileModel) -> Unit = {},
    downloadingAttachmentKey: String? = null,
    canReanalyze: Boolean = false,
    reanalyzing: Boolean = false,
    onReanalyze: () -> Unit = {},
) {
    Surface(
        color = MaterialTheme.colorScheme.surfaceVariant,
        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        shape = scaledRadius(14.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(
                    text = authorLabel,
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    modifier = Modifier.weight(1f),
                )
                Text(
                    text = formatLongDateTime(response.createdAt),
                    style = MaterialTheme.typography.labelSmall,
                )
            }
            if (!response.comment.isNullOrBlank()) {
                Text(
                    text = response.comment,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurface,
                )
            }
            // samaradorlik-6fo: Gemini relevance verdict + reasoning + reanalyze.
            RelevanceBlock(
                response = response,
                canReanalyze = canReanalyze,
                reanalyzing = reanalyzing,
                onReanalyze = onReanalyze,
            )
            response.files.forEach { f ->
                AttachmentRow(
                    label = f.filename,
                    sublabel = formatBytes(f.sizeBytes),
                    onRemove = null,
                    onClick = { onAttachmentClicked(f) },
                    isLoading = downloadingAttachmentKey == "${f.taskId}:${f.id}",
                )
            }
        }
    }
}

/**
 * samaradorlik-6fo.4 — Gemini relevance verdict badge + reasoning on a response
 * card (reviewer view). No i18n lib — inline Uzbek latin, per repo convention.
 */
@Composable
private fun RelevanceBlock(
    response: TaskResponseModel,
    canReanalyze: Boolean,
    reanalyzing: Boolean,
    onReanalyze: () -> Unit,
) {
    val sem = HokimiyatColors.semantic
    val status = response.relevanceStatus
    val score = response.relevanceScore
    val verdict = response.relevanceVerdict

    val pill: Triple<String, Color, Color> = when {
        status == "pending" -> Triple(
            "Tahlil kutilmoqda…",
            MaterialTheme.colorScheme.surfaceVariant,
            MaterialTheme.colorScheme.onSurfaceVariant,
        )
        status == "failed" -> Triple(
            "Tahlil mavjud emas",
            MaterialTheme.colorScheme.surfaceVariant,
            MaterialTheme.colorScheme.onSurfaceVariant,
        )
        verdict == "irrelevant" -> Triple(
            "Mos emas · ${score ?: "?"}/100",
            sem.dangerContainer,
            sem.danger,
        )
        else -> Triple(
            "Mos · ${score ?: "?"}/100",
            sem.successContainer,
            sem.success,
        )
    }

    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Pill(text = pill.first, background = pill.second, foreground = pill.third)
            if (canReanalyze) {
                if (reanalyzing) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(14.dp),
                        strokeWidth = 2.dp,
                    )
                } else {
                    Text(
                        text = "Qayta tahlil qilish",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.clickable(onClick = onReanalyze),
                    )
                }
            }
        }
        if (status == "done" && !response.relevanceReasoning.isNullOrBlank()) {
            Text(
                text = response.relevanceReasoning,
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun AttachmentRow(
    label: String,
    sublabel: String?,
    onRemove: (() -> Unit)?,
    onClick: (() -> Unit)? = null,
    isLoading: Boolean = false,
) {
    Surface(
        color = MaterialTheme.colorScheme.surfaceVariant,
        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        shape = scaledRadius(14.dp),
        modifier = Modifier
            .fillMaxWidth()
            .then(
                if (onClick != null && !isLoading) Modifier.clickable(onClick = onClick)
                else Modifier,
            ),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = label,
                    style = MaterialTheme.typography.bodySmall,
                    fontWeight = biasedWeight(FontWeight.Medium),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (sublabel != null) {
                    Text(
                        text = sublabel,
                        style = MaterialTheme.typography.labelSmall,
                    )
                }
            }
            if (isLoading) {
                CircularProgressIndicator(
                    strokeWidth = 2.dp,
                    modifier = Modifier.size(16.dp),
                )
            }
            if (onRemove != null) {
                Surface(
                    color = Color.Transparent,
                    shape = scaledRadius(6.dp),
                    modifier = Modifier
                        .heightIn(min = 28.dp)
                        .clickable(onClick = onRemove),
                ) {
                    Text(
                        text = "✕",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = biasedWeight(FontWeight.Bold),
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                }
            }
        }
    }
}

private fun formatBytes(bytes: Long): String {
    if (bytes <= 0) return "—"
    val kb = bytes / 1024.0
    if (kb < 1024) return "${"%.1f".format(kb)} KB"
    val mb = kb / 1024.0
    return "${"%.1f".format(mb)} MB"
}

@Composable
private fun TimestampFooter(task: TaskDetailModel) {
    Column(
        modifier = Modifier.padding(top = 8.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        Text(
            text = stringResource(I18nR.string.tasks_detail_created_at)
                .replace("{value}", formatLongDateTime(task.createdAt)),
            style = MaterialTheme.typography.bodySmall,
            fontWeight = roleWeight(WeightRole.Times),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (task.completedAt != null) {
            Text(
                text = stringResource(I18nR.string.tasks_detail_completed_at)
                    .replace("{value}", formatLongDateTime(task.completedAt)),
                style = MaterialTheme.typography.bodySmall,
                fontWeight = roleWeight(WeightRole.Times),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        // samaradorlik-a4g: cancellation timestamp — web TaskDrawer parity.
        if (task.cancelledAt != null) {
            Text(
                text = stringResource(I18nR.string.tasks_detail_cancelled_at)
                    .replace("{value}", formatLongDateTime(task.cancelledAt)),
                style = MaterialTheme.typography.bodySmall,
                fontWeight = roleWeight(WeightRole.Times),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

/** M2 pill — 11sp/700, 10×4 padding, fully rounded. */
@Composable
private fun Pill(text: String, background: Color, foreground: Color) {
    Surface(
        color = background,
        contentColor = foreground,
        shape = RoundedCornerShape(50),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = roleWeight(WeightRole.Badges),
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
        )
    }
}

/** Web-parity outline badge (task type) — hairline border, no fill. */
@Composable
private fun OutlinePill(text: String) {
    Surface(
        color = Color.Transparent,
        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        shape = RoundedCornerShape(50),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = roleWeight(WeightRole.Badges),
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
        )
    }
}

/**
 * Web-parity locked banner — shown while status == Locked. Mirrors the web
 * drawer's zinc "Bog'liq topshiriqlar tugamaguncha qulflangan" card.
 */
@Composable
private fun LockedCard() {
    Surface(
        color = MaterialTheme.colorScheme.surfaceVariant,
        contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        shape = scaledRadius(14.dp),
        border = customBorder(),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Icon(
                imageVector = Icons.Outlined.Lock,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(18.dp),
            )
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    text = stringResource(I18nR.string.tasks_detail_locked_title),
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = roleWeight(WeightRole.Titles),
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Text(
                    text = stringResource(I18nR.string.tasks_detail_locked_body),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

/**
 * Web-parity approver card — renders the latest round's L0 approval row
 * (round badge · approver name · decision chip · reason). Approver name is
 * resolved against the assignee list, matching the web drawer.
 */
@Composable
private fun ApproverCard(approvals: List<TaskApprovalModel>, task: TaskDetailModel) {
    val latestRound = approvals.maxOf { it.round }
    val row = approvals.firstOrNull { it.round == latestRound && it.level == 0 }
        ?: approvals.first()
    val approverName = row.approverName
        ?: task.assignees.firstOrNull { it.userId == row.approverId }?.fullName
        ?: row.approverId?.take(8)
        ?: "—"
    val colors = approvalDecisionColors(row.decision)
    PanelCard {
        Row(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            OutlinePill(text = "R${row.round}")
            Text(
                text = approverName,
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 13.sp),
                fontWeight = roleWeight(WeightRole.Titles),
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false),
            )
            Pill(
                text = approvalDecisionLabel(row.decision),
                background = colors.background,
                foreground = colors.foreground,
            )
            if (!row.reason.isNullOrBlank()) {
                Text(
                    text = row.reason,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
            }
        }
    }
}

/** Web-parity outline action button (e.g. "Men bajardim"). */
@Composable
private fun SecondaryActionButton(text: String, onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        contentColor = MaterialTheme.colorScheme.onSurface,
        shape = scaledRadius(14.dp),
        border = customBorder() ?: BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .clickable(onClick = onClick),
    ) {
        Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
            Text(
                text = text,
                style = MaterialTheme.typography.labelLarge,
                fontWeight = biasedWeight(FontWeight.SemiBold),
            )
        }
    }
}

/**
 * Web-parity creator decision row (canApproveNow) — emerald Approve fill +
 * danger Reject. Reject opens a reason form first (see [RejectReasonForm]).
 */
@Composable
private fun ApproveRejectActions(
    isSubmitting: Boolean,
    onApprove: () -> Unit,
    onReject: () -> Unit,
) {
    val sem = HokimiyatColors.semantic
    Row(
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Box(
            contentAlignment = Alignment.Center,
            modifier = Modifier
                .weight(1f)
                .heightIn(min = 48.dp)
                .clip(scaledRadius(14.dp))
                .background(sem.success)
                .clickable(enabled = !isSubmitting, onClick = onApprove),
        ) {
            if (isSubmitting) {
                CircularProgressIndicator(
                    strokeWidth = 2.dp,
                    color = Color.White,
                    modifier = Modifier.size(20.dp),
                )
            } else {
                Text(
                    text = stringResource(I18nR.string.tasks_detail_approve),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    color = Color.White,
                )
            }
        }
        Surface(
            color = sem.dangerContainer,
            contentColor = sem.danger,
            shape = scaledRadius(14.dp),
            modifier = Modifier
                .weight(1f)
                .heightIn(min = 48.dp)
                .clickable(enabled = !isSubmitting, onClick = onReject),
        ) {
            Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                Text(
                    text = stringResource(I18nR.string.tasks_detail_reject),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                )
            }
        }
    }
}

/** Web-parity reject-reason form — ≥3-char justification before submitting. */
@Composable
private fun RejectReasonForm(
    reason: String,
    isSubmitting: Boolean,
    onReasonChanged: (String) -> Unit,
    onCancel: () -> Unit,
    onSubmit: () -> Unit,
    // samaradorlik-y03: reused for the executor removal-request form — same
    // ≥3-char reason layout, different title + submit label.
    title: String = stringResource(I18nR.string.tasks_detail_reject_reason),
    submitLabel: String = stringResource(I18nR.string.tasks_detail_reject),
) {
    val canSubmit = reason.trim().length >= REASON_MIN_LEN && !isSubmitting
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            text = title,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = biasedWeight(FontWeight.SemiBold),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        OutlinedTextField(
            value = reason,
            onValueChange = onReasonChanged,
            placeholder = { Text(stringResource(I18nR.string.tasks_detail_overdue_reason_placeholder)) },
            shape = scaledRadius(14.dp),
            minLines = 2,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 80.dp),
        )
        Row(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Surface(
                color = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.onSurface,
                shape = scaledRadius(14.dp),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 48.dp)
                    .clickable(enabled = !isSubmitting, onClick = onCancel),
            ) {
                Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                    Text(
                        text = stringResource(I18nR.string.common_cancel),
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                }
            }
            val sem = HokimiyatColors.semantic
            Surface(
                color = if (canSubmit) sem.danger else sem.dangerContainer,
                contentColor = if (canSubmit) Color.White else sem.danger,
                shape = scaledRadius(14.dp),
                modifier = Modifier
                    .weight(1f)
                    .heightIn(min = 48.dp)
                    .clickable(enabled = canSubmit, onClick = onSubmit),
            ) {
                Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                    if (isSubmitting) {
                        CircularProgressIndicator(
                            strokeWidth = 2.dp,
                            color = if (canSubmit) Color.White else sem.danger,
                            modifier = Modifier.size(20.dp),
                        )
                    } else {
                        Text(
                            text = submitLabel,
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = biasedWeight(FontWeight.SemiBold),
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ErrorBanner(message: String) {
    val sem = HokimiyatColors.semantic
    Surface(
        color = sem.dangerContainer,
        contentColor = sem.danger,
        modifier = Modifier.fillMaxWidth(),
        shape = scaledRadius(14.dp),
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
        )
    }
}

@Composable
private fun NotFoundOrError(message: String, onRetry: () -> Unit) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                text = message,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Box(
                contentAlignment = Alignment.Center,
                modifier = Modifier
                    .heightIn(min = 44.dp)
                    .clip(scaledRadius(14.dp))
                    .background(VoicelyBrush.accent())
                    .clickable(onClick = onRetry),
            ) {
                Text(
                    text = stringResource(I18nR.string.common_retry),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    color = Color.White,
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 10.dp),
                )
            }
        }
    }
}

private fun TaskDetailModel.isOverdue(): Boolean {
    val dl = deadline ?: return false
    return status != TaskStatus.Completed && dl.isBefore(Instant.now())
}

private fun formatLongDateTime(instant: Instant): String =
    instant.atZone(ZoneId.systemDefault()).format(LONG_DT_FMT)

/** M2 tile value — "Bugun 15:00" / "Ertaga 09:30" / "12 iyul, 15:00". */
@Composable
private fun formatDeadlineShort(deadline: Instant): String {
    val zone = ZoneId.systemDefault()
    val zoned = deadline.atZone(zone)
    val date = zoned.toLocalDate()
    val today = LocalDate.now(zone)
    val time = zoned.format(TIME_FMT)
    return when (date) {
        today -> "${stringResource(I18nR.string.common_today)} $time"
        today.plusDays(1) -> "${stringResource(I18nR.string.common_tomorrow)} $time"
        else -> zoned.format(SHORT_DT_FMT)
    }
}

/** Relative timestamps for the comment thread ("2 soat oldin", "Kecha"). */
@Composable
private fun formatRelativeTime(instant: Instant): String {
    val diff = Duration.between(instant, Instant.now())
    val zone = ZoneId.systemDefault()
    val date = instant.atZone(zone).toLocalDate()
    val today = LocalDate.now(zone)
    return when {
        diff < Duration.ofMinutes(1) -> stringResource(I18nR.string.common_just_now)
        diff < Duration.ofHours(1) -> stringResource(I18nR.string.common_time_min_ago)
            .replace("{value}", diff.toMinutes().toString())
        date == today -> stringResource(I18nR.string.common_time_hour_ago)
            .replace("{value}", diff.toHours().toString())
        date == today.minusDays(1) -> stringResource(I18nR.string.common_yesterday)
        else -> instant.atZone(zone).format(SHORT_DT_FMT)
    }
}

@Composable
private fun formatCountdown(deadline: Instant): Pair<String, DeadlineUnit> {
    val diff = Duration.between(Instant.now(), deadline)
    val abs = diff.abs()
    return when {
        abs.toDays() >= 1 -> {
            val days = abs.toDays().toInt()
            pluralStringResource(I18nR.plurals.common_dur_day, days, days) to DeadlineUnit.Days
        }
        abs.toHours() >= 1 -> {
            val hours = abs.toHours().toInt()
            pluralStringResource(I18nR.plurals.common_dur_hour, hours, hours) to DeadlineUnit.Hours
        }
        else -> {
            val mins = abs.toMinutes().toInt()
            pluralStringResource(I18nR.plurals.common_dur_min, mins, mins) to DeadlineUnit.Minutes
        }
    }
}

private val LONG_DT_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("dd MMM yyyy, HH:mm", Locale.getDefault())

private val SHORT_DT_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("dd MMM, HH:mm", Locale.getDefault())

private val TIME_FMT: DateTimeFormatter =
    DateTimeFormatter.ofPattern("HH:mm", Locale.getDefault())

private const val REASON_MIN_LEN = 3

@Preview(showBackground = true)
@Composable
private fun TaskDetailScreenPreview() {
    HokimiyatTheme {
        TaskDetailScreen(
            state = TaskDetailUiState(
                isLoading = false,
                task = TaskDetailModel(
                    id = "t1",
                    title = "Byudjet hisobotini tayyorlash",
                    description = "2026-yil 2-chorak byudjet ijrosini tahlil qiling va bo'limlar kesimida hisobot tayyorlang.",
                    status = TaskStatus.InProgress,
                    priority = TaskPriority.High,
                    type = uz.hokimiyat.feature.tasks.domain.TaskType.Team,
                    deadline = Instant.now().plus(Duration.ofHours(8)),
                    activeBlockerCount = 1,
                    flags = listOf(TaskFlag.Blocked, TaskFlag.Delayed),
                    overdueReason = null,
                    tags = listOf("hisobot", "moliya"),
                    createdAt = Instant.now().minus(Duration.ofDays(2)),
                    completedAt = null,
                    assignees = listOf(
                        TaskDetailAssignee(
                            "u1", "Sarvar Toshmatov", "sarvar@hokimiyat.uz", true, "ST",
                            status = TaskStatus.Completed, notificationOutcome = "sent",
                        ),
                        TaskDetailAssignee(
                            "u2", "G'ayrat Aliyev", "gayrat@hokimiyat.uz", false, "GA",
                            status = TaskStatus.InProgress, notificationOutcome = "pending",
                        ),
                    ),
                    allowedTransitions = listOf(
                        TaskStatus.InReview, TaskStatus.Cancelled,
                    ),
                ),
                canPostComment = true,
                commentTotal = 2,
                comments = listOf(
                    TaskCommentModel(
                        id = "c1",
                        taskId = "t1",
                        authorId = "u1",
                        authorFullName = "Sarvar Toshmatov",
                        content = "Moliya bo'limidan ma'lumot kutilmoqda — shuning uchun vaqtincha bloklandi.",
                        createdAt = Instant.now().minus(Duration.ofHours(2)),
                    ),
                    TaskCommentModel(
                        id = "c2",
                        taskId = "t1",
                        authorId = "u2",
                        authorFullName = "G'ayrat Aliyev",
                        content = "Men o'z qismimni yakunladim, tasdiqlashni kutmoqda.",
                        createdAt = Instant.now().minus(Duration.ofHours(26)),
                    ),
                ),
            ),
            onBack = {},
            onRefresh = {},
            onTransitionRequested = {},
            onReasonChanged = {},
            onTransitionCancel = {},
            onTransitionSubmit = {},
        )
    }
}

@Preview(showBackground = true)
@Composable
private fun TaskDetailScreenReasonPreview() {
    HokimiyatTheme {
        TaskDetailScreen(
            state = TaskDetailUiState(
                isLoading = false,
                task = TaskDetailModel(
                    id = "t1",
                    title = "Sentyabr oyiga hisobot",
                    description = null,
                    status = TaskStatus.InProgress,
                    priority = TaskPriority.Medium,
                    type = uz.hokimiyat.feature.tasks.domain.TaskType.Simple,
                    deadline = Instant.now().minus(Duration.ofHours(2)),
                    activeBlockerCount = 0,
                    flags = emptyList(),
                    overdueReason = null,
                    tags = emptyList(),
                    createdAt = Instant.now().minus(Duration.ofDays(2)),
                    completedAt = null,
                    assignees = emptyList(),
                    allowedTransitions = listOf(TaskStatus.InReview, TaskStatus.Cancelled),
                ),
                transition = PendingTransition(
                    to = TaskStatus.Cancelled,
                    kind = TransitionFormKind.Reason,
                    reason = "Boshqa bo'limdan",
                ),
            ),
            onBack = {},
            onRefresh = {},
            onTransitionRequested = {},
            onReasonChanged = {},
            onTransitionCancel = {},
            onTransitionSubmit = {},
        )
    }
}
