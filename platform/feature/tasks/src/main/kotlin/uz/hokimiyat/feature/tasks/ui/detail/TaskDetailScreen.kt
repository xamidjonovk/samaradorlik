package uz.hokimiyat.feature.tasks.ui.detail

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import uz.hokimiyat.core.designsystem.theme.CardShape
import uz.hokimiyat.core.designsystem.theme.HokimiyatColors
import uz.hokimiyat.core.designsystem.theme.HokimiyatTheme
import uz.hokimiyat.core.designsystem.theme.customBorder
import uz.hokimiyat.core.designsystem.theme.scaledRadius
import uz.hokimiyat.core.designsystem.component.DeadlineLabel
import uz.hokimiyat.core.designsystem.component.DeadlineUnit
import uz.hokimiyat.core.designsystem.theme.biasedWeight
import uz.hokimiyat.core.ui.error.userMessage
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.ui.list.FlagChipRow
import uz.hokimiyat.feature.tasks.ui.list.priorityChipColors
import uz.hokimiyat.feature.tasks.ui.list.priorityLabel
import uz.hokimiyat.feature.tasks.ui.list.priorityStripeColor
import uz.hokimiyat.feature.tasks.ui.list.statusChipColors
import uz.hokimiyat.feature.tasks.ui.list.statusLabel
import uz.hokimiyat.core.i18n.R as I18nR

/**
 * Stateless task detail. Mirrors the read-only scope of
 * `mobile/app/tasks/[id].tsx`: header card, deadline tile, description,
 * assignees list, status-transition row. Status changes that require a
 * reason (cancellation per §12) inline-replace the chip row with a reason
 * field + cancel/confirm buttons — no modal sheet, same layout shift as the
 * RN client so users don't lose context.
 */
@OptIn(ExperimentalMaterial3Api::class)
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
    onCommentDraftChanged: (String) -> Unit = {},
    onCommentSubmit: () -> Unit = {},
    onLoadOlderComments: () -> Unit = {},
    onCommentsTabActivated: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    Surface(
        color = MaterialTheme.colorScheme.background,
        modifier = modifier.fillMaxSize(),
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            TopAppBar(
                title = { Text(stringResource(I18nR.string.tasks_detail_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Outlined.ArrowBack,
                            contentDescription = stringResource(I18nR.string.common_go_back),
                        )
                    }
                },
                actions = {
                    if (state.isRefreshing) {
                        CircularProgressIndicator(
                            strokeWidth = 2.dp,
                            modifier = Modifier
                                .padding(end = 16.dp)
                                .size(18.dp),
                        )
                    }
                },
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
                else -> DetailTabs(
                    state = state,
                    onAttachmentClicked = onAttachmentClicked,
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
                    onCommentsTabActivated = onCommentsTabActivated,
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DetailBody(
    task: TaskDetailModel,
    softError: uz.hokimiyat.core.common.error.AppError?,
    transition: PendingTransition?,
    transitionError: uz.hokimiyat.core.common.error.AppError?,
    ancestors: List<TaskAncestorModel>,
    children: List<TaskChildModel>,
    lastRejection: TaskRejectionModel?,
    canCreateSubtask: Boolean,
    responses: List<TaskResponseModel>,
    responseDraft: ResponseDraft,
    canSubmitResponse: Boolean,
    descendantResponseGroups: List<DescendantResponseGroup>,
    downloadingAttachmentKey: String?,
    onAttachmentClicked: (TaskResponseFileModel) -> Unit,
    onTransitionRequested: (TaskStatus) -> Unit,
    onReasonChanged: (String) -> Unit,
    onTransitionCancel: () -> Unit,
    onTransitionSubmit: () -> Unit,
    onResponseCommentChanged: (String) -> Unit,
    onResponseFilesPicked: (List<Uri>) -> Unit,
    onResponseFileRemoved: (String) -> Unit,
    onResponseSubmit: () -> Unit,
    onCreateSubtask: () -> Unit,
) {
    val scroll = rememberScrollState()
    Column(
        modifier = Modifier
            .fillMaxSize()
            .imePadding()
            .verticalScroll(scroll)
            .padding(vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (softError != null) {
            val fallback = stringResource(I18nR.string.common_unexpected_error)
            ErrorBanner(message = softError.userMessage() ?: fallback)
        }

        HeaderCard(task = task)

        if (lastRejection != null) {
            // projects-l350: persistent rejection banner so creator + every
            // assignee in the chain can see why the task was sent back, even
            // after status drops to in_progress for the resubmit cycle.
            val approverName = task.assignees
                .firstOrNull { it.userId == lastRejection.approverId }
                ?.fullName
                ?: lastRejection.approverId.take(8)
            SectionCard(title = "Rad etildi (R${lastRejection.round})") {
                Text(
                    text = approverName,
                    style = MaterialTheme.typography.bodyMedium,
                )
                if (!lastRejection.reason.isNullOrBlank()) {
                    Text(
                        text = lastRejection.reason,
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }

        if (ancestors.isNotEmpty()) {
            SectionCard(title = "Ota topshiriq zanjiri") {
                ancestors.forEachIndexed { idx, anc ->
                    Text(
                        text = "${idx + 1}. ${anc.title} · ${anc.status.wire}",
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }

        DeadlineCard(deadline = task.deadline, isOverdue = task.isOverdue())

        if (canCreateSubtask) {
            CreateSubtaskCard(onClick = onCreateSubtask)
        }

        if (children.isNotEmpty()) {
            SectionCard(title = "Sub-topshiriqlar (${children.size})") {
                children.forEach { c ->
                    val prefix = if (c.depth == 0) "•" else "└"
                    Text(
                        text = "$prefix ${c.title} · ${c.status.wire}",
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(start = (c.depth * 16).dp),
                    )
                }
            }
        }

        if (task.description != null) {
            SectionCard(title = stringResource(I18nR.string.tasks_detail_description)) {
                Text(
                    text = task.description,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
            }
        }

        if (task.overdueReason != null) {
            SectionCard(title = stringResource(I18nR.string.tasks_detail_overdue_reason)) {
                val sem = HokimiyatColors.semantic
                Surface(
                    color = sem.dangerContainer,
                    contentColor = sem.danger,
                    shape = scaledRadius(8.dp),
                ) {
                    Text(
                        text = task.overdueReason,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                    )
                }
            }
        }

        if (task.tags.isNotEmpty()) {
            SectionCard(title = stringResource(I18nR.string.tasks_detail_tags)) {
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
        }

        SectionCard(
            title = stringResource(I18nR.string.tasks_detail_assignees)
                .replace("{count}", task.assignees.size.toString()),
        ) {
            if (task.assignees.isEmpty()) {
                Text(
                    text = stringResource(I18nR.string.tasks_detail_tile_people_empty),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                task.assignees.forEach { a -> AssigneeRow(assignee = a) }
            }
        }

        // projects-q7t9.3: chronological list of executor responses on this
        // task. Visible to anyone reading the task; composer below is gated.
        if (responses.isNotEmpty()) {
            SectionCard(title = "Ijro javoblari (${responses.size})") {
                responses.forEach { r ->
                    ResponseRow(
                        response = r,
                        authorLabel = r.authorFullName,
                        onAttachmentClicked = onAttachmentClicked,
                        downloadingAttachmentKey = downloadingAttachmentKey,
                    )
                }
            }
        }

        // projects-xehn: aggregated TaskResponses from descendant sub-tasks,
        // grouped per sub-task so the creator-chain reviewer scans them
        // without drilling per node. Backend gates to the chain; section is
        // hidden when caller is outside it (server returns 403, ViewModel
        // leaves the list empty).
        if (descendantResponseGroups.isNotEmpty()) {
            val totalCount = descendantResponseGroups.sumOf { it.items.size }
            SectionCard(
                title = stringResource(I18nR.string.tasks_detail_descendant_responses)
                    .replace("{count}", totalCount.toString()),
            ) {
                descendantResponseGroups.forEach { group ->
                    DescendantResponseGroupCard(
                        group = group,
                        onAttachmentClicked = onAttachmentClicked,
                        downloadingAttachmentKey = downloadingAttachmentKey,
                    )
                }
            }
        }

        if (canSubmitResponse) {
            SectionCard(title = "Javob qo'shish") {
                ResponseComposer(
                    draft = responseDraft,
                    onCommentChanged = onResponseCommentChanged,
                    onFilesPicked = onResponseFilesPicked,
                    onFileRemoved = onResponseFileRemoved,
                    onSubmit = onResponseSubmit,
                )
                if (responseDraft.error != null) {
                    val fallback = stringResource(I18nR.string.common_unexpected_error)
                    Spacer(Modifier.height(8.dp))
                    ErrorBanner(message = responseDraft.error.userMessage() ?: fallback)
                }
            }
        }

        if (task.allowedTransitions.isNotEmpty()) {
            SectionCard(title = stringResource(I18nR.string.tasks_detail_change_status)) {
                if (transition?.needsReason == true) {
                    ReasonForm(
                        transition = transition,
                        onReasonChanged = onReasonChanged,
                        onCancel = onTransitionCancel,
                        onSubmit = onTransitionSubmit,
                    )
                } else {
                    TransitionRow(
                        statuses = task.allowedTransitions,
                        isSubmitting = transition?.isSubmitting == true,
                        onClick = onTransitionRequested,
                    )
                }
                if (transitionError != null) {
                    val fallback = stringResource(I18nR.string.common_unexpected_error)
                    Spacer(Modifier.height(8.dp))
                    ErrorBanner(message = transitionError.userMessage() ?: fallback)
                }
            }
        }

        // projects-vn02: comment thread moved to its own tab — see CommentsTabBody.

        TimestampFooter(task = task)
        Spacer(Modifier.height(72.dp)) // breathing room above the floating tab bar
    }
}

/**
 * projects-vn02: tabbed shell over the existing detail body — splits "Vazifa"
 * (status, deadline, description, sub-tasks, responses, transitions) from
 * "Izohlar" (the comment thread + composer) so mobile users don't scroll past
 * the entire detail to read or post a comment. Selection is `rememberSaveable`
 * so config changes / process-death restoration land back on the same pane.
 * The Izohlar tab carries a count + an unread dot — the dot clears when the
 * tab activates (see [onCommentsTabActivated]).
 */
@Composable
private fun DetailTabs(
    state: TaskDetailUiState,
    onAttachmentClicked: (TaskResponseFileModel) -> Unit,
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
    onCommentsTabActivated: () -> Unit,
) {
    val task = state.task ?: return
    var selected by rememberSaveable { mutableStateOf(0) }

    LaunchedEffect(selected, state.lastCommentAt) {
        if (selected == 1) onCommentsTabActivated()
    }

    Column(modifier = Modifier.fillMaxSize()) {
        TabRow(selectedTabIndex = selected) {
            Tab(
                selected = selected == 0,
                onClick = { selected = 0 },
                text = { Text(stringResource(I18nR.string.tasks_detail_tab_task)) },
            )
            Tab(
                selected = selected == 1,
                onClick = { selected = 1 },
                text = {
                    Box {
                        Text(
                            text = stringResource(I18nR.string.tasks_detail_tab_comments)
                                .replace("{count}", state.commentTotal.toString()),
                        )
                        if (state.hasUnreadComments && selected != 1) {
                            Box(
                                modifier = Modifier
                                    .align(Alignment.TopEnd)
                                    .size(8.dp)
                                    .background(
                                        HokimiyatColors.semantic.danger,
                                        CircleShape,
                                    ),
                            )
                        }
                    }
                },
            )
        }

        when (selected) {
            0 -> DetailBody(
                task = task,
                softError = state.error,
                transition = state.transition,
                transitionError = state.transitionError,
                ancestors = state.ancestors,
                children = state.children,
                lastRejection = state.lastRejection,
                canCreateSubtask = state.canCreateSubtask,
                responses = state.responses,
                responseDraft = state.responseDraft,
                canSubmitResponse = state.canSubmitResponse,
                descendantResponseGroups = state.descendantResponseGroups,
                downloadingAttachmentKey = state.downloadingAttachmentKey,
                onAttachmentClicked = onAttachmentClicked,
                onTransitionRequested = onTransitionRequested,
                onReasonChanged = onReasonChanged,
                onTransitionCancel = onTransitionCancel,
                onTransitionSubmit = onTransitionSubmit,
                onResponseCommentChanged = onResponseCommentChanged,
                onResponseFilesPicked = onResponseFilesPicked,
                onResponseFileRemoved = onResponseFileRemoved,
                onResponseSubmit = onResponseSubmit,
                onCreateSubtask = onCreateSubtask,
            )
            else -> CommentsTabBody(
                comments = state.comments,
                commentTotal = state.commentTotal,
                viewerId = state.viewerId,
                canPostComment = state.canPostComment,
                commentDraft = state.commentDraft,
                commentsError = state.commentsError,
                onLoadOlderComments = onLoadOlderComments,
                onCommentDraftChanged = onCommentDraftChanged,
                onCommentSubmit = onCommentSubmit,
            )
        }
    }
}

/**
 * projects-vn02: comment-thread pane. Same content as the prior inline
 * SectionCard, lifted into its own scrollable so the composer's keyboard
 * doesn't fight with the rest of the detail body.
 */
@Composable
private fun CommentsTabBody(
    comments: List<TaskCommentModel>,
    commentTotal: Int,
    viewerId: String?,
    canPostComment: Boolean,
    commentDraft: CommentDraft,
    commentsError: uz.hokimiyat.core.common.error.AppError?,
    onLoadOlderComments: () -> Unit,
    onCommentDraftChanged: (String) -> Unit,
    onCommentSubmit: () -> Unit,
) {
    val scroll = rememberScrollState()
    Column(
        modifier = Modifier
            .fillMaxSize()
            .imePadding()
            .verticalScroll(scroll)
            .padding(vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (canPostComment || comments.isNotEmpty()) {
            SectionCard(title = "Izohlar (${commentTotal})") {
                CommentThreadBlock(
                    comments = comments,
                    commentTotal = commentTotal,
                    viewerId = viewerId,
                    canPost = canPostComment,
                    draft = commentDraft,
                    error = commentsError,
                    onLoadOlder = onLoadOlderComments,
                    onDraftChanged = onCommentDraftChanged,
                    onSubmit = onCommentSubmit,
                )
            }
        } else {
            Text(
                text = "Izoh mavjud emas",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(horizontal = 16.dp),
            )
        }
        Spacer(Modifier.height(72.dp))
    }
}

/**
 * projects-2jnn.5 — append-only thread renderer + composer. Mirrors
 * frontend/src/components/tasks/CommentThread.tsx scope: asc list, "Eskilarni
 * ko'rish" pager, optimistic-friendly bubbles (own messages right-aligned),
 * and a Send button gated on a non-blank trimmed body.
 */
@Composable
private fun CommentThreadBlock(
    comments: List<TaskCommentModel>,
    commentTotal: Int,
    viewerId: String?,
    canPost: Boolean,
    draft: CommentDraft,
    error: uz.hokimiyat.core.common.error.AppError?,
    onLoadOlder: () -> Unit,
    onDraftChanged: (String) -> Unit,
    onSubmit: () -> Unit,
) {
    val hasOlder = comments.size < commentTotal
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (hasOlder) {
            Surface(
                color = MaterialTheme.colorScheme.surface,
                contentColor = MaterialTheme.colorScheme.primary,
                shape = scaledRadius(8.dp),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 36.dp)
                    .clickable(onClick = onLoadOlder),
            ) {
                Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                    Text(
                        text = "Eskilarni ko'rish (${commentTotal - comments.size})",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                }
            }
        }
        if (error != null) {
            val fallback = stringResource(I18nR.string.common_unexpected_error)
            ErrorBanner(message = error.userMessage() ?: fallback)
        }
        if (comments.isEmpty()) {
            Text(
                text = "Izohlar yo'q. Birinchi bo'lib yozing.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 8.dp),
            )
        }
        comments.forEach { c ->
            CommentBubble(comment = c, isMine = viewerId != null && c.authorId == viewerId)
        }
        if (canPost) {
            CommentComposer(
                draft = draft,
                onChange = onDraftChanged,
                onSubmit = onSubmit,
            )
        }
    }
}

@Composable
private fun CommentBubble(comment: TaskCommentModel, isMine: Boolean) {
    val isPending = comment.id.startsWith("tmp-")
    val initial = comment.authorFullName.firstOrNull()?.uppercaseChar()?.toString() ?: "?"
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (isMine) Arrangement.End else Arrangement.Start,
        verticalAlignment = Alignment.Top,
    ) {
        if (!isMine) {
            CommentAvatar(initial = initial, isMine = false)
            Spacer(Modifier.width(8.dp))
        }
        Surface(
            color = if (isMine) MaterialTheme.colorScheme.primaryContainer
            else MaterialTheme.colorScheme.surfaceVariant,
            contentColor = if (isMine) MaterialTheme.colorScheme.onPrimaryContainer
            else MaterialTheme.colorScheme.onSurfaceVariant,
            shape = scaledRadius(14.dp),
            modifier = Modifier
                .widthIn(max = 280.dp)
                .alpha(if (isPending) 0.6f else 1f),
        ) {
            Column(
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(
                        text = comment.authorFullName,
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        text = formatLongDateTime(comment.createdAt),
                        style = MaterialTheme.typography.labelSmall,
                    )
                }
                Text(
                    text = comment.content,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
        if (isMine) {
            Spacer(Modifier.width(8.dp))
            CommentAvatar(initial = initial, isMine = true)
        }
    }
}

@Composable
private fun CommentAvatar(initial: String, isMine: Boolean) {
    Box(
        modifier = Modifier
            .size(28.dp)
            .clip(CircleShape)
            .background(
                if (isMine) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.surfaceVariant,
            ),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = initial,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = biasedWeight(FontWeight.Bold),
            color = if (isMine) MaterialTheme.colorScheme.onPrimary
            else MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun CommentComposer(
    draft: CommentDraft,
    onChange: (String) -> Unit,
    onSubmit: () -> Unit,
) {
    val canSubmit = draft.content.trim().isNotEmpty() && !draft.isSubmitting
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        OutlinedTextField(
            value = draft.content,
            onValueChange = onChange,
            placeholder = { Text("Izoh yozing…") },
            shape = scaledRadius(14.dp),
            minLines = 2,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 72.dp),
        )
        if (draft.error != null) {
            val fallback = stringResource(I18nR.string.common_unexpected_error)
            ErrorBanner(message = draft.error.userMessage() ?: fallback)
        }
        Surface(
            color = if (canSubmit) MaterialTheme.colorScheme.primary
            else MaterialTheme.colorScheme.primaryContainer,
            contentColor = if (canSubmit) MaterialTheme.colorScheme.onPrimary
            else MaterialTheme.colorScheme.onPrimaryContainer,
            shape = scaledRadius(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 44.dp)
                .clickable(enabled = canSubmit, onClick = onSubmit),
        ) {
            Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                if (draft.isSubmitting) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        modifier = Modifier.size(18.dp),
                        color = MaterialTheme.colorScheme.onPrimary,
                    )
                } else {
                    Text(
                        text = "Yuborish",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun HeaderCard(task: TaskDetailModel) {
    // Signature 20dp task card — stripe fused to the clipped left edge.
    val cardShape = scaledRadius(20.dp)
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = cardShape,
        shadowElevation = 6.dp,
        tonalElevation = 0.dp,
        border = customBorder(),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp)
            .clip(cardShape),
    ) {
        Row {
            Box(
                modifier = Modifier
                    .width(4.dp)
                    .heightIn(min = 96.dp)
                    .background(priorityStripeColor(task.priority)),
            )
            Column(
                modifier = Modifier
                    .padding(16.dp)
                    .fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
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
                    val priorityColors = priorityChipColors(task.priority)
                    Pill(
                        text = priorityLabel(task.priority),
                        background = priorityColors.background,
                        foreground = priorityColors.foreground,
                    )
                    if (task.activeBlockerCount > 0) {
                        val sem = HokimiyatColors.semantic
                        Pill(
                            text = stringResource(I18nR.string.tasks_detail_blocker_count)
                                .replace("{count}", task.activeBlockerCount.toString()),
                            background = sem.dangerContainer,
                            foreground = sem.danger,
                        )
                    }
                }
                FlagChipRow(flags = task.flags)

                Text(
                    text = task.title,
                    style = MaterialTheme.typography.titleLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
                    color = MaterialTheme.colorScheme.onSurface,
                )
            }
        }
    }
}

@Composable
private fun DeadlineCard(deadline: Instant?, isOverdue: Boolean) {
    val sem = HokimiyatColors.semantic
    val container = when {
        deadline == null -> MaterialTheme.colorScheme.surface
        isOverdue -> sem.dangerContainer
        else -> sem.successContainer
    }
    val foreground = when {
        deadline == null -> MaterialTheme.colorScheme.onSurfaceVariant
        isOverdue -> sem.danger
        else -> sem.success
    }
    Surface(
        color = container,
        contentColor = foreground,
        shape = scaledRadius(16.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp),
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(
                text = stringResource(I18nR.string.tasks_detail_tile_deadline),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                text = deadline?.let(::formatLongDateTime)
                    ?: stringResource(I18nR.string.tasks_detail_tile_no_deadline),
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            if (deadline != null) {
                val (countdown, unit) = formatCountdown(deadline)
                val template = if (isOverdue) {
                    stringResource(I18nR.string.tasks_detail_countdown_past)
                } else {
                    stringResource(I18nR.string.tasks_detail_countdown_left)
                }
                DeadlineLabel(
                    text = template.replace("{value}", countdown),
                    unit = unit,
                    textStyle = MaterialTheme.typography.bodySmall,
                    fontWeight = biasedWeight(FontWeight.Medium),
                )
            }
        }
    }
}

/**
 * projects-l34g — entry point to spawn a sub-task under the current task.
 * Mirrors frontend's `Sub-topshiriq yaratish` outline button. Visible only
 * when [TaskDetailUiState.canCreateSubtask] is true (creator or assignee on
 * a non-terminal task).
 */
@Composable
private fun CreateSubtaskCard(onClick: () -> Unit) {
    Surface(
        color = MaterialTheme.colorScheme.surface,
        contentColor = MaterialTheme.colorScheme.primary,
        shape = scaledRadius(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp)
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

@Composable
private fun SectionCard(title: String, content: @Composable () -> Unit) {
    Card {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.labelMedium,
                fontWeight = biasedWeight(FontWeight.SemiBold),
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            content()
        }
    }
}

@Composable
private fun Card(content: @Composable () -> Unit) {
    // Voicely panel — 16dp radius, borderless with a soft shadow (design uses a
    // flat elevated card, not a hairline outline).
    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = scaledRadius(16.dp),
        shadowElevation = 4.dp,
        tonalElevation = 0.dp,
        border = customBorder(),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp),
    ) {
        content()
    }
}

@Composable
private fun AssigneeRow(assignee: TaskDetailAssignee) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Box(
            modifier = Modifier
                .size(36.dp)
                .clip(CircleShape)
                .background(
                    if (assignee.isResponsible) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.surfaceVariant,
                ),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = assignee.initial,
                style = MaterialTheme.typography.labelMedium,
                fontWeight = biasedWeight(FontWeight.Bold),
                color = if (assignee.isResponsible) MaterialTheme.colorScheme.onPrimary
                else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = assignee.fullName,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = biasedWeight(FontWeight.Medium),
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = assignee.email,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (assignee.isResponsible) {
            Pill(
                text = stringResource(I18nR.string.tasks_detail_responsible),
                background = MaterialTheme.colorScheme.primaryContainer,
                foreground = MaterialTheme.colorScheme.onPrimaryContainer,
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun TransitionRow(
    statuses: List<TaskStatus>,
    isSubmitting: Boolean,
    onClick: (TaskStatus) -> Unit,
) {
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        statuses.forEach { status ->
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
        if (isSubmitting) {
            CircularProgressIndicator(
                strokeWidth = 2.dp,
                modifier = Modifier
                    .padding(horizontal = 4.dp)
                    .size(20.dp),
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

        val confirmBg = if (canSubmit) MaterialTheme.colorScheme.primary
            else MaterialTheme.colorScheme.primaryContainer
        val confirmFg = if (canSubmit) MaterialTheme.colorScheme.onPrimary
            else MaterialTheme.colorScheme.onPrimaryContainer
        Surface(
            color = confirmBg,
            contentColor = confirmFg,
            shape = scaledRadius(14.dp),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp)
                .clickable(enabled = canSubmit, onClick = onSubmit),
        ) {
            Box(contentAlignment = Alignment.Center, modifier = Modifier.fillMaxSize()) {
                if (draft.isSubmitting) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        color = confirmFg,
                        modifier = Modifier.size(20.dp),
                    )
                } else {
                    Text(
                        text = "Yuborish",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = biasedWeight(FontWeight.SemiBold),
                    )
                }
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
        modifier = Modifier.padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        Text(
            text = stringResource(I18nR.string.tasks_detail_created_at)
                .replace("{value}", formatLongDateTime(task.createdAt)),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (task.completedAt != null) {
            Text(
                text = stringResource(I18nR.string.tasks_detail_completed_at)
                    .replace("{value}", formatLongDateTime(task.completedAt)),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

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
            fontWeight = biasedWeight(FontWeight.Medium),
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
        )
    }
}

@Composable
private fun ErrorBanner(message: String) {
    val sem = HokimiyatColors.semantic
    Surface(
        color = sem.dangerContainer,
        contentColor = sem.danger,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp),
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
            Surface(
                color = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                shape = scaledRadius(14.dp),
                modifier = Modifier
                    .heightIn(min = 44.dp)
                    .clickable(onClick = onRetry),
            ) {
                Text(
                    text = stringResource(I18nR.string.common_retry),
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = biasedWeight(FontWeight.SemiBold),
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
                    title = "Sentyabr oyiga hisobot tayyorlash",
                    description = "Bo'lim ish faoliyati bo'yicha hisobot. Statistik ma'lumotlar va xulosalar.",
                    status = TaskStatus.InProgress,
                    priority = TaskPriority.High,
                    deadline = Instant.now().plus(Duration.ofHours(8)),
                    activeBlockerCount = 1,
                    flags = listOf(TaskFlag.Delayed),
                    overdueReason = null,
                    tags = listOf("hisobot", "moliya"),
                    createdAt = Instant.now().minus(Duration.ofDays(2)),
                    completedAt = null,
                    assignees = listOf(
                        TaskDetailAssignee("u1", "Anvar Karimov", "anvar@hokimiyat.uz", true, "A"),
                        TaskDetailAssignee("u2", "Bobur Yusupov", "bobur@hokimiyat.uz", false, "B"),
                    ),
                    allowedTransitions = listOf(
                        TaskStatus.InReview, TaskStatus.Cancelled,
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
