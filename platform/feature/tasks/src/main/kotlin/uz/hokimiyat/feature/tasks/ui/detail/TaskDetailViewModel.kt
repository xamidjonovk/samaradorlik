package uz.hokimiyat.feature.tasks.ui.detail

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.realtime.TaskCommentRealtime
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.database.entity.TaskWithAssignees
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import java.time.format.DateTimeParseException
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskTransitionsUseCase
import uz.hokimiyat.feature.tasks.domain.TaskType

@HiltViewModel
class TaskDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val taskRepository: TaskRepository,
    private val transitions: TaskTransitionsUseCase,
    private val authRepository: AuthRepository,
    private val commentRealtime: TaskCommentRealtime,
    private val appPreferences: AppPreferences,
    @ApplicationContext private val appContext: Context,
) : ViewModel() {

    // projects-l34g: signed-in user id drives the subtask-create gate
    // (creator or assignee + non-terminal status). Eager hot value so the
    // first state emission has a viewer rather than null.
    private val viewerId: StateFlow<String?> = authRepository.userIdFlow
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    // projects-2jnn.5: super-admin gate for comment access mirrors the
    // backend `_can_access_task_comments` (super_admin OR creator OR
    // assignee). Loaded once from cached AuthUser; a null role downgrades
    // gracefully to participant-only checks.
    private val _viewerRole = MutableStateFlow<String?>(null)

    private val taskId: String = checkNotNull(savedStateHandle.get<String>(ARG_ID)) {
        "TaskDetailViewModel requires \"$ARG_ID\" in SavedStateHandle"
    }

    private val cached = MutableStateFlow<TaskWithAssignees?>(null)
    private val _isLoading = MutableStateFlow(true)
    private val _isRefreshing = MutableStateFlow(false)
    private val _error = MutableStateFlow<AppError?>(null)
    private val _transition = MutableStateFlow<PendingTransition?>(null)
    private val _transitionError = MutableStateFlow<AppError?>(null)
    private val _ancestors = MutableStateFlow<List<TaskAncestorModel>>(emptyList())
    private val _children = MutableStateFlow<List<TaskChildModel>>(emptyList())
    private val _lastRejection = MutableStateFlow<TaskRejectionModel?>(null)
    private val _responses = MutableStateFlow<List<TaskResponseModel>>(emptyList())
    // samaradorlik-6fo.4: response ids with an in-flight reanalyze request.
    private val _reanalyzing = MutableStateFlow<Set<String>>(emptySet())
    val reanalyzing: StateFlow<Set<String>> = _reanalyzing.asStateFlow()
    private val _responseDraft = MutableStateFlow(ResponseDraft())
    private val _descendantResponseGroups =
        MutableStateFlow<List<DescendantResponseGroup>>(emptyList())
    private val _downloadingAttachmentKey = MutableStateFlow<String?>(null)
    private val _openAttachment = MutableStateFlow<OpenAttachmentEvent?>(null)
    private val _attachmentError = MutableStateFlow<AppError?>(null)
    private val _comments = MutableStateFlow<List<TaskCommentModel>>(emptyList())
    private val _commentTotal = MutableStateFlow(0)
    private val _commentPageSize = MutableStateFlow(COMMENT_PAGE_DEFAULT)
    private val _commentDraft = MutableStateFlow(CommentDraft())
    private val _commentsError = MutableStateFlow<AppError?>(null)
    // Web-parity: approval chain (loaded when status === in_review) + in-flight
    // approve/reject flag driving the CTA row.
    private val _approvals = MutableStateFlow<List<TaskApprovalModel>>(emptyList())
    private val _approvalSubmitting = MutableStateFlow(false)
    private val _rejectReason = MutableStateFlow<String?>(null)
    private val _approvalError = MutableStateFlow<AppError?>(null)
    // samaradorlik-y03: executor removal-request form. `_removalReason` is null
    // when the form is closed, "" when open+empty (mirrors _rejectReason).
    private val _removalReason = MutableStateFlow<String?>(null)
    private val _removalSubmitting = MutableStateFlow(false)
    private val _removalError = MutableStateFlow<AppError?>(null)
    private val _removalRequested = MutableStateFlow(false)

    init {
        // Same hot-subscription pattern as TaskListViewModel: cache emits
        // first, then network refresh writes through Room and re-emits. A
        // failed refresh keeps the cached row visible under a soft banner.
        taskRepository.observeByIdWithAssignees(taskId)
            .onEach { result ->
                when (result) {
                    is Result.Success -> {
                        cached.value = result.data
                        _error.value = null
                    }
                    is Result.Failure -> _error.value = result.error
                }
                _isLoading.value = false
                _isRefreshing.value = false
            }
            .launchIn(viewModelScope)
        loadHierarchy()
        // projects-2jnn.5: bind the per-task WS channel for comment fan-out.
        // Subscription intent persists across reconnects (handled inside
        // WebSocketClient); we only need to (re)load the thread on each event.
        commentRealtime.subscribe(taskId)
        commentRealtime.commentCreated(taskId)
            .onEach { evt ->
                // Skip our own optimistic-then-confirmed insert: the
                // server-echoed event arrives after the mutation already wrote
                // the row, and a refetch would redundantly rebuild the list.
                if (evt.commentId != null && _comments.value.any { it.id == evt.commentId }) {
                    return@onEach
                }
                refreshComments()
            }
            .launchIn(viewModelScope)
        viewModelScope.launch { refreshComments() }
        viewModelScope.launch {
            _viewerRole.value = authRepository.currentUser()?.role
        }
    }

    override fun onCleared() {
        super.onCleared()
        commentRealtime.unsubscribe(taskId)
    }

    private fun loadHierarchy() {
        viewModelScope.launch {
            // projects-r4x6: descendants endpoint returns the full subtree
            // (recursive). The flat task list is scoped to direct
            // creator/assignee involvement, so this is the only surface where
            // an ancestor sees sub-tasks delegated further down the chain.
            taskRepository.descendants(taskId).onSuccess { list ->
                val byParent = list.groupBy { it.parentTaskId }
                val flat = mutableListOf<TaskChildModel>()
                val visited = mutableSetOf<String>()
                fun walk(parentId: String?, depth: Int) {
                    for (dto in byParent[parentId].orEmpty()) {
                        if (!visited.add(dto.id)) continue
                        val s = TaskStatus.fromWire(dto.status) ?: continue
                        flat += TaskChildModel(
                            id = dto.id,
                            title = dto.title,
                            status = s,
                            deadline = dto.deadline?.let {
                                runCatching { java.time.Instant.parse(it) }.getOrNull()
                            },
                            depth = depth,
                            parentTaskId = if (parentId == taskId) null else parentId,
                        )
                        walk(dto.id, depth + 1)
                    }
                }
                walk(taskId, 0)
                _children.value = flat
                if (flat.isNotEmpty()) refreshDescendantResponses()
            }
            taskRepository.ancestors(taskId).onSuccess { list ->
                // Drop the trailing "self" entry; the breadcrumb only shows
                // the path UP to the current task.
                _ancestors.value = list.dropLast(1).mapNotNull { dto ->
                    val s = TaskStatus.fromWire(dto.status) ?: return@mapNotNull null
                    TaskAncestorModel(id = dto.id, title = dto.title, status = s)
                }
            }
            // projects-l350: latest REJECTED approval is on the live TaskDto
            // but not in Room, so pull it through the dedicated helper. Refresh
            // alongside hierarchy so the banner stays in sync with the rest of
            // the detail screen.
            taskRepository.loadLastRejection(taskId).onSuccess { dto ->
                _lastRejection.value = dto?.let {
                    TaskRejectionModel(
                        approverId = it.approverId,
                        round = it.round,
                        reason = it.reason,
                        decidedAt = it.decidedAt?.let { ts ->
                            runCatching { java.time.Instant.parse(ts) }.getOrNull()
                        },
                    )
                }
            }
            refreshResponses()
            refreshApprovals()
        }
    }

    /**
     * Web-parity: fetch the approval chain so the detail screen renders the
     * "Tasdiqlovchi" line. Web fetches only when status === in_review; the
     * backend 403s / empties for other states, so a swallowed failure simply
     * leaves the section hidden.
     */
    private suspend fun refreshApprovals() {
        if (cached.value?.task?.status != "in_review") {
            _approvals.value = emptyList()
            return
        }
        taskRepository.listApprovals(taskId).onSuccess { list ->
            _approvals.value = list.map { dto ->
                TaskApprovalModel(
                    id = dto.id,
                    level = dto.level,
                    round = dto.round,
                    approverId = dto.approverId,
                    approverName = dto.approverName,
                    decision = dto.decision,
                    reason = dto.reason,
                )
            }
        }
    }

    /**
     * projects-xehn — pull aggregated descendant responses + group per
     * sub-task. Server 403s callers outside the creator chain; we swallow
     * the failure so the section simply stays hidden in that case.
     */
    private suspend fun refreshDescendantResponses() {
        taskRepository.descendantResponses(taskId).onSuccess { list ->
            val grouped = list.groupBy { it.subTask.id }
                .map { (_, rows) ->
                    val first = rows.first().subTask
                    DescendantResponseGroup(
                        subTaskId = first.id,
                        subTaskTitle = first.title,
                        depth = first.depth,
                        items = rows.map { dto ->
                            TaskResponseModel(
                                id = dto.id,
                                authorId = dto.authorId,
                                authorFullName = dto.author.fullName,
                                comment = dto.comment?.takeIf { it.isNotBlank() },
                                createdAt = runCatching {
                                    java.time.Instant.parse(dto.createdAt)
                                }.getOrDefault(java.time.Instant.EPOCH),
                                files = dto.files.map {
                                    TaskResponseFileModel(
                                        id = it.id,
                                        taskId = it.taskId,
                                        filename = it.filename,
                                        sizeBytes = it.sizeBytes,
                                    )
                                },
                                relevanceScore = dto.relevanceScore,
                                relevanceVerdict = dto.relevanceVerdict,
                                relevanceReasoning = dto.relevanceReasoning,
                                relevanceStatus = dto.relevanceStatus,
                            )
                        }.sortedBy { it.createdAt },
                    )
                }
                .sortedWith(compareBy({ it.depth }, { it.subTaskTitle }))
            _descendantResponseGroups.value = grouped
        }
    }

    /**
     * projects-2jnn.5 — refetch the comment thread at the current cumulative
     * page size. Errors flip [_commentsError] without dropping the existing
     * rows so the UI keeps showing the last good thread under a soft banner.
     */
    private suspend fun refreshComments() {
        taskRepository.listComments(
            taskId = taskId,
            page = 1,
            pageSize = _commentPageSize.value,
        )
            .onSuccess { dto ->
                _comments.value = dto.data.map { row ->
                    TaskCommentModel(
                        id = row.id,
                        taskId = row.taskId,
                        authorId = row.userId,
                        authorFullName = row.author.fullName,
                        content = row.content,
                        createdAt = runCatching { java.time.Instant.parse(row.createdAt) }
                            .getOrDefault(java.time.Instant.EPOCH),
                    )
                }
                _commentTotal.value = dto.total
                _commentsError.value = null
            }
            .onFailure { _commentsError.value = it }
    }

    private suspend fun refreshResponses() {
        taskRepository.listResponses(taskId).onSuccess { list ->
            _responses.value = list.map { dto ->
                TaskResponseModel(
                    id = dto.id,
                    authorId = dto.authorId,
                    authorFullName = dto.author.fullName,
                    comment = dto.comment?.takeIf { it.isNotBlank() },
                    createdAt = runCatching { java.time.Instant.parse(dto.createdAt) }
                        .getOrDefault(java.time.Instant.EPOCH),
                    files = dto.files.map {
                        TaskResponseFileModel(
                            id = it.id,
                            taskId = it.taskId,
                            filename = it.filename,
                            sizeBytes = it.sizeBytes,
                        )
                    },
                    relevanceScore = dto.relevanceScore,
                    relevanceVerdict = dto.relevanceVerdict,
                    relevanceReasoning = dto.relevanceReasoning,
                    relevanceStatus = dto.relevanceStatus,
                )
            }
        }
    }

    val state: StateFlow<TaskDetailUiState> = combine(
        listOf(
            cached,
            _isLoading,
            _isRefreshing,
            _error,
            _transition,
            _transitionError,
            _ancestors,
            _children,
            _lastRejection,
            viewerId,
            _responses,
            _responseDraft,
            _descendantResponseGroups,
            _downloadingAttachmentKey,
            _openAttachment,
            _attachmentError,
            _comments,
            _commentTotal,
            _commentPageSize,
            _commentDraft,
            _commentsError,
            _viewerRole,
            appPreferences.taskCommentSeen,
            _approvals,
            _approvalSubmitting,
            _rejectReason,
            _approvalError,
            _removalReason,
            _removalSubmitting,
            _removalError,
            _removalRequested,
        ),
    ) { values ->
        @Suppress("UNCHECKED_CAST")
        val cachedRow = values[0] as TaskWithAssignees?
        val viewer = values[9] as String?
        val viewerRole = values[21] as String?
        @Suppress("UNCHECKED_CAST")
        val ancestors = values[6] as List<TaskAncestorModel>
        @Suppress("UNCHECKED_CAST")
        val children = values[7] as List<TaskChildModel>
        @Suppress("UNCHECKED_CAST")
        val responses = values[10] as List<TaskResponseModel>
        val draft = values[11] as ResponseDraft
        @Suppress("UNCHECKED_CAST")
        val descendantGroups = values[12] as List<DescendantResponseGroup>
        @Suppress("UNCHECKED_CAST")
        val comments = values[16] as List<TaskCommentModel>
        @Suppress("UNCHECKED_CAST")
        val seenMap = values[22] as Map<String, String>
        @Suppress("UNCHECKED_CAST")
        val approvals = values[23] as List<TaskApprovalModel>
        val approvalSubmitting = values[24] as Boolean
        val rejectReason = values[25] as String?
        val approvalError = values[26] as AppError?
        val removalReason = values[27] as String?
        val removalSubmitting = values[28] as Boolean
        val removalError = values[29] as AppError?
        val removalRequested = values[30] as Boolean
        val lastCommentAt = cachedRow?.task?.lastCommentAt
        val seenAt = seenMap[cachedRow?.task?.id]?.let(::parseInstantOrNull)
        val hasUnread = lastCommentAt != null && (seenAt == null || lastCommentAt.isAfter(seenAt))
        // Web-parity executor/creator gates (TASK_FLOW.md §5, §4).
        val isCreator = cachedRow != null && viewer != null && cachedRow.task.creatorId == viewer
        val myAssignee = cachedRow?.assignees?.firstOrNull { it.userId == viewer }
        val isInProgress = cachedRow?.task?.status == "in_progress"
        val allExecutorsDone = cachedRow != null &&
            cachedRow.assignees.isNotEmpty() &&
            cachedRow.assignees.all { it.status == "completed" }
        val canSelfComplete = isInProgress && myAssignee != null && myAssignee.status != "completed"
        // canApproveNow (web): in_review + viewer is the pending approver. The
        // pending-approver pointer isn't cached on-device, so approximate with
        // the creator identity; the backend re-checks on submit.
        val canApproveReject = cachedRow?.task?.status == "in_review" && isCreator
        // samaradorlik-y03: web `removalEligible` = isAssignee && !isCreator &&
        // !isTerminal && status != "locked". Backend re-checks on submit.
        val canRequestRemoval = cachedRow != null &&
            myAssignee != null &&
            !isCreator &&
            cachedRow.task.status !in TERMINAL_STATUSES &&
            cachedRow.task.status != "locked"
        TaskDetailUiState(
            task = cachedRow?.toModel(),
            isLoading = (values[1] as Boolean) && values[0] == null,
            isRefreshing = values[2] as Boolean,
            error = values[3] as AppError?,
            transition = values[4] as PendingTransition?,
            transitionError = values[5] as AppError?,
            ancestors = ancestors,
            children = children,
            lastRejection = values[8] as TaskRejectionModel?,
            canCreateSubtask = cachedRow.canCreateSubtask(viewer),
            responses = responses,
            responseDraft = draft,
            canSubmitResponse = cachedRow.canSubmitResponse(viewer),
            descendantResponseGroups = descendantGroups,
            downloadingAttachmentKey = values[13] as String?,
            openAttachment = values[14] as OpenAttachmentEvent?,
            attachmentError = values[15] as AppError?,
            comments = comments,
            commentTotal = values[17] as Int,
            commentPageSize = values[18] as Int,
            commentDraft = values[19] as CommentDraft,
            canPostComment = cachedRow.canPostComment(viewer, viewerRole),
            commentsError = values[20] as AppError?,
            viewerId = viewer,
            lastCommentAt = lastCommentAt,
            hasUnreadComments = hasUnread,
            approvals = approvals,
            viewerIsCreator = isCreator,
            canSelfComplete = canSelfComplete,
            allExecutorsDone = allExecutorsDone,
            canApproveReject = canApproveReject,
            approvalSubmitting = approvalSubmitting,
            rejectReason = rejectReason,
            approvalError = approvalError,
            canRequestRemoval = canRequestRemoval,
            removalReason = removalReason,
            removalSubmitting = removalSubmitting,
            removalError = removalError,
            removalRequested = removalRequested,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
        initialValue = TaskDetailUiState(),
    )

    fun refresh() {
        if (_isRefreshing.value) return
        _isRefreshing.value = true
        viewModelScope.launch {
            taskRepository.refreshOne(taskId)
                .onSuccess { _error.value = null }
                .onFailure { _error.value = it }
            refreshApprovals()
            _isRefreshing.value = false
        }
    }

    /**
     * projects-vn02: clear the unread-comment dot when the user activates the
     * Izohlar tab. Persists the row's currently-known [last_comment_at] so
     * any newer comments arriving via WS still surface on next render.
     */
    fun markCommentsSeen() {
        val ts = cached.value?.task?.lastCommentAt ?: return
        viewModelScope.launch {
            appPreferences.markTaskCommentSeen(taskId, ts.toString())
        }
    }

    /**
     * Stage a status change. Transitions that need a reason stay pending
     * until [submitTransition] — the screen renders the reason field.
     * projects-q7t9.3: send-for-review is now a plain status flip — executor
     * submits a TaskResponse separately while task is IN_PROGRESS.
     */
    fun onTransitionRequested(to: TaskStatus) {
        val current = cached.value?.task?.status?.let(TaskStatus::fromWire) ?: return
        if (!transitions.canTransition(current, to)) return
        _transitionError.value = null
        if (transitions.needsReason(current, to)) {
            _transition.update { PendingTransition(to = to, kind = TransitionFormKind.Reason) }
        } else {
            fireTransition(to = to, reason = null)
        }
    }

    fun onReasonChanged(reason: String) {
        _transition.update { it?.copy(reason = reason) }
    }

    fun onTransitionCancel() {
        _transition.value = null
        _transitionError.value = null
    }

    /**
     * Submit a pending transition. Currently only Reason kind requires a
     * separate submit step (≥3-char justification); silent transitions fire
     * directly from [onTransitionRequested].
     */
    fun submitTransition() {
        val pending = _transition.value ?: return
        if (pending.isSubmitting) return
        when (pending.kind) {
            TransitionFormKind.Reason -> {
                if (pending.reason.trim().length < REASON_MIN_LEN) return
                fireTransition(to = pending.to, reason = pending.reason.trim())
            }
            TransitionFormKind.None -> Unit
        }
    }

    // ---- executor self-complete + approval (web parity) --------------------

    /**
     * Web-parity "Men bajardim" (TASK_FLOW.md §5): executor marks their own
     * per-executor row COMPLETED without moving Task.status. The write-through
     * persist re-emits the assignee list so the CTA disappears and the
     * "Ko'rikka yuborish" gate re-evaluates.
     */
    fun onSelfComplete() {
        val viewer = viewerId.value ?: return
        _transitionError.value = null
        viewModelScope.launch {
            taskRepository.updateAssigneeStatus(
                taskId = taskId,
                userId = viewer,
                status = "completed",
            ).onFailure { _transitionError.value = it }
        }
    }

    /** Web-parity: creator approves the in_review task. Refreshes after — the
     *  backend may auto-flip status to COMPLETED once the chain is approved. */
    fun onApprove() {
        if (_approvalSubmitting.value) return
        _approvalSubmitting.value = true
        _approvalError.value = null
        viewModelScope.launch {
            taskRepository.approve(taskId, reason = null)
                .onSuccess {
                    taskRepository.refreshOne(taskId)
                    refreshApprovals()
                }
                .onFailure { _approvalError.value = it }
            _approvalSubmitting.value = false
        }
    }

    /** Web-parity: open the reject reason form (≥3-char justification). */
    fun onRejectRequested() {
        _approvalError.value = null
        _rejectReason.value = ""
    }

    fun onRejectReasonChanged(reason: String) {
        _rejectReason.update { if (it == null) it else reason }
    }

    fun onRejectCancel() {
        _rejectReason.value = null
        _approvalError.value = null
    }

    /** Web-parity: submit the rejection — server reverts the task to IN_PROGRESS. */
    fun submitReject() {
        val reason = _rejectReason.value?.trim() ?: return
        if (reason.length < REASON_MIN_LEN || _approvalSubmitting.value) return
        _approvalSubmitting.value = true
        _approvalError.value = null
        viewModelScope.launch {
            taskRepository.reject(taskId, reason)
                .onSuccess {
                    _rejectReason.value = null
                    taskRepository.refreshOne(taskId)
                    refreshApprovals()
                }
                .onFailure { _approvalError.value = it }
            _approvalSubmitting.value = false
        }
    }

    // ---- executor removal request (samaradorlik-y03, TASK_FLOW.md §8) --------

    /** Open the removal-request reason form (≥3-char justification). */
    fun onRemovalRequested() {
        _removalError.value = null
        _removalReason.value = ""
    }

    fun onRemovalReasonChanged(reason: String) {
        _removalReason.update { if (it == null) it else reason }
    }

    fun onRemovalCancel() {
        _removalReason.value = null
        _removalError.value = null
    }

    /**
     * Submit the removal request. Backend files a PENDING request for the
     * creator to decide; the task row is unchanged, so we surface a one-shot
     * "requested" acknowledgement flag rather than mutating status.
     */
    fun submitRemovalRequest() {
        val reason = _removalReason.value?.trim() ?: return
        if (reason.length < REASON_MIN_LEN || _removalSubmitting.value) return
        _removalSubmitting.value = true
        _removalError.value = null
        viewModelScope.launch {
            taskRepository.createRemovalRequest(taskId, reason)
                .onSuccess {
                    _removalReason.value = null
                    _removalRequested.value = true
                }
                .onFailure { _removalError.value = it }
            _removalSubmitting.value = false
        }
    }

    /** Acknowledge the one-shot "removal requested" notice so it doesn't recur. */
    fun onRemovalRequestedAcknowledged() {
        _removalRequested.value = false
    }

    // ---- response composer (q7t9.3) ----------------------------------------

    fun onResponseCommentChanged(comment: String) {
        _responseDraft.update { it.copy(comment = comment) }
    }

    /**
     * Files queued from the system picker. Resolved here so the screen
     * forwards only opaque [Uri] strings; metadata feeds the chip row without
     * re-querying the resolver on every recomposition.
     */
    fun onResponseFilesPicked(uris: List<Uri>) {
        if (uris.isEmpty()) return
        val resolved = uris.mapNotNull { uri -> resolveFileMeta(uri) }
        if (resolved.isEmpty()) return
        _responseDraft.update { current ->
            val existing = current.pendingFiles.map { it.uri }.toSet()
            current.copy(pendingFiles = current.pendingFiles + resolved.filter { it.uri !in existing })
        }
    }

    fun onResponseFileRemoved(uri: String) {
        _responseDraft.update { it.copy(pendingFiles = it.pendingFiles.filterNot { f -> f.uri == uri }) }
    }

    /**
     * Upload pending files in order, collect ids, then POST the response.
     * Upload failure preserves already-collected ids so a retry resumes
     * instead of replaying. Server enforces task.status === IN_PROGRESS and
     * caller is an assignee.
     */
    fun submitResponse() {
        val draft = _responseDraft.value
        if (draft.isSubmitting) return
        if (draft.comment.isBlank() && draft.pendingFiles.isEmpty() && draft.uploadedAttachmentIds.isEmpty()) {
            return
        }
        _responseDraft.update { it.copy(isSubmitting = true, error = null) }
        viewModelScope.launch {
            val collected = draft.uploadedAttachmentIds.toMutableList()
            for (file in draft.pendingFiles) {
                val bytes = readBytes(file.uri) ?: run {
                    _responseDraft.update {
                        it.copy(
                            isSubmitting = false,
                            error = AppError.Unknown(message = "Faylni o'qib bo'lmadi"),
                        )
                    }
                    return@launch
                }
                val result = taskRepository.uploadFile(
                    taskId = taskId,
                    fileName = file.name,
                    contentType = file.contentType,
                    bytes = bytes,
                )
                when (result) {
                    is Result.Success -> {
                        collected += result.data.id
                        _responseDraft.update { cur ->
                            cur.copy(
                                pendingFiles = cur.pendingFiles.filterNot { it.uri == file.uri },
                                uploadedAttachmentIds = collected.toList(),
                            )
                        }
                    }
                    is Result.Failure -> {
                        _responseDraft.update { it.copy(isSubmitting = false, error = result.error) }
                        return@launch
                    }
                }
            }
            taskRepository.createResponse(
                taskId = taskId,
                comment = draft.comment.trim().takeIf { it.isNotBlank() },
                attachmentIds = collected,
            )
                .onSuccess {
                    _responseDraft.value = ResponseDraft()
                    refreshResponses()
                }
                .onFailure { err ->
                    _responseDraft.update { it.copy(isSubmitting = false, error = err) }
                }
        }
    }

    /**
     * samaradorlik-6fo.4 — reviewer re-runs the Gemini relevance analysis on a
     * response. The row flips to pending immediately (refetch), and the worker
     * repopulates the verdict async.
     */
    fun reanalyzeResponse(responseId: String) {
        if (_reanalyzing.value.contains(responseId)) return
        _reanalyzing.update { it + responseId }
        viewModelScope.launch {
            taskRepository.reanalyzeResponse(taskId = taskId, responseId = responseId)
                .onSuccess { refreshResponses() }
            _reanalyzing.update { it - responseId }
        }
    }

    // ---- comment thread (2jnn.5) -------------------------------------------

    fun onCommentDraftChanged(content: String) {
        _commentDraft.update { it.copy(content = content, error = null) }
    }

    /**
     * Pull older messages by widening the cumulative page size and refetching.
     * No client-side merge: the list endpoint is asc + paginated, so a single
     * larger window is simpler than reconciling overlapping pages on insert.
     */
    fun loadOlderComments() {
        val current = _commentPageSize.value
        if (current >= _commentTotal.value && _commentTotal.value > 0) return
        _commentPageSize.value = current + COMMENT_PAGE_DEFAULT
        viewModelScope.launch { refreshComments() }
    }

    /**
     * Post the trimmed draft. Optimistic insert with a `tmp-` id so the
     * thread updates immediately; on success we replace it with the
     * server-echoed row (carrying the canonical id, formatted timestamp, and
     * the resolved author full_name). Failure rolls the optimistic row back
     * and surfaces the server's detail under the input.
     */
    fun submitComment() {
        val draft = _commentDraft.value
        val content = draft.content.trim()
        if (content.isEmpty() || draft.isSubmitting) return
        val viewer = viewerId.value
        val tempId = "tmp-${System.currentTimeMillis()}"
        val optimistic = TaskCommentModel(
            id = tempId,
            taskId = taskId,
            authorId = viewer.orEmpty(),
            authorFullName = viewerFullName() ?: "…",
            content = content,
            createdAt = java.time.Instant.now(),
        )
        _comments.update { it + optimistic }
        _commentTotal.update { it + 1 }
        _commentDraft.update { it.copy(isSubmitting = true, error = null) }

        viewModelScope.launch {
            taskRepository.createComment(taskId = taskId, content = content)
                .onSuccess { dto ->
                    val confirmed = TaskCommentModel(
                        id = dto.id,
                        taskId = dto.taskId,
                        authorId = dto.userId,
                        authorFullName = dto.author.fullName,
                        content = dto.content,
                        createdAt = runCatching { java.time.Instant.parse(dto.createdAt) }
                            .getOrDefault(optimistic.createdAt),
                    )
                    _comments.update { list ->
                        list.map { if (it.id == tempId) confirmed else it }
                    }
                    _commentDraft.value = CommentDraft()
                }
                .onFailure { err ->
                    _comments.update { list -> list.filterNot { it.id == tempId } }
                    _commentTotal.update { (it - 1).coerceAtLeast(0) }
                    _commentDraft.update {
                        it.copy(isSubmitting = false, error = err, content = content)
                    }
                }
        }
    }

    /**
     * Best-effort viewer display name pulled from the cached task's assignee
     * list — covers the common case where the commenter is an assignee. The
     * creator may not be in that list; in that case the optimistic row falls
     * back to "…" until the server echo replaces it.
     */
    private fun viewerFullName(): String? {
        val viewer = viewerId.value ?: return null
        val task = cached.value ?: return null
        return task.assignees.firstOrNull { it.userId == viewer }?.fullName
    }

    // ---- attachment download (3dz9) ----------------------------------------

    /**
     * projects-3dz9 — stream a TaskFile attachment to cacheDir and emit
     * [OpenAttachmentEvent]. The Route opens it via FileProvider+ACTION_VIEW.
     * Per-row spinner driven by [downloadingAttachmentKey] (`taskId:fileId`)
     * so taps on other attachments stay live.
     */
    fun onAttachmentClicked(file: TaskResponseFileModel) {
        val key = "${file.taskId}:${file.id}"
        if (_downloadingAttachmentKey.value == key) return
        _downloadingAttachmentKey.value = key
        _attachmentError.value = null
        viewModelScope.launch {
            taskRepository.downloadAttachment(
                taskId = file.taskId,
                fileId = file.id,
                fileName = file.filename,
            )
                .onSuccess { f ->
                    _openAttachment.value = OpenAttachmentEvent(
                        filePath = f.absolutePath,
                        contentType = guessContentType(file.filename),
                    )
                }
                .onFailure { _attachmentError.value = it }
            _downloadingAttachmentKey.value = null
        }
    }

    fun consumeOpenAttachment() {
        _openAttachment.value = null
    }

    fun dismissAttachmentError() {
        _attachmentError.value = null
    }

    private fun guessContentType(filename: String): String? {
        val ext = filename.substringAfterLast('.', "").lowercase()
        return when (ext) {
            "pdf" -> "application/pdf"
            "png" -> "image/png"
            "jpg", "jpeg" -> "image/jpeg"
            "gif" -> "image/gif"
            "doc" -> "application/msword"
            "docx" -> "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            "xls" -> "application/vnd.ms-excel"
            "xlsx" -> "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            "txt" -> "text/plain"
            else -> null
        }
    }

    private fun fireTransition(to: TaskStatus, reason: String?) {
        _transition.update {
            it?.copy(isSubmitting = true)
                ?: PendingTransition(to = to, kind = TransitionFormKind.None, isSubmitting = true)
        }
        viewModelScope.launch {
            taskRepository.updateStatus(
                id = taskId,
                wireStatus = to.wire,
                overdueReason = reason,
            )
                .onSuccess {
                    _transition.value = null
                    _transitionError.value = null
                    refreshApprovals()
                }
                .onFailure { err ->
                    _transitionError.value = err
                    _transition.update { it?.copy(isSubmitting = false) }
                }
        }
    }

    private fun resolveFileMeta(uri: Uri): PendingFile? {
        val resolver = appContext.contentResolver
        var name: String? = null
        var size: Long = 0L
        runCatching {
            resolver.query(uri, null, null, null, null)?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val nameIdx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    val sizeIdx = cursor.getColumnIndex(OpenableColumns.SIZE)
                    if (nameIdx >= 0 && !cursor.isNull(nameIdx)) name = cursor.getString(nameIdx)
                    if (sizeIdx >= 0 && !cursor.isNull(sizeIdx)) size = cursor.getLong(sizeIdx)
                }
            }
        }
        val safeName = name ?: uri.lastPathSegment ?: "file"
        return PendingFile(
            uri = uri.toString(),
            name = safeName,
            sizeBytes = size,
            contentType = resolver.getType(uri),
        )
    }

    private suspend fun readBytes(uriString: String): ByteArray? = withContext(Dispatchers.IO) {
        runCatching {
            appContext.contentResolver.openInputStream(Uri.parse(uriString))?.use { it.readBytes() }
        }.getOrNull()
    }

    private fun TaskWithAssignees.toModel(): TaskDetailModel {
        val current = TaskStatus.fromWire(task.status) ?: TaskStatus.Created
        return TaskDetailModel(
            id = task.id,
            title = task.title,
            description = task.description?.takeIf { it.isNotBlank() },
            status = current,
            priority = TaskPriority.fromWire(task.priority) ?: TaskPriority.Medium,
            type = TaskType.fromWire(task.type) ?: TaskType.Simple,
            deadline = task.deadline,
            activeBlockerCount = task.activeBlockerCount,
            flags = task.activeFlags.mapNotNull(TaskFlag::fromWire),
            overdueReason = task.overdueReason?.takeIf { it.isNotBlank() },
            tags = task.tags,
            createdAt = task.createdAt,
            completedAt = task.completedAt,
            cancelledAt = task.cancelledAt,
            cancellationReason = task.cancellationReason?.takeIf { it.isNotBlank() },
            assignees = assignees.map { a ->
                TaskDetailAssignee(
                    userId = a.userId,
                    fullName = a.fullName,
                    email = a.email,
                    isResponsible = a.isResponsible,
                    initial = a.fullName.firstOrNull()?.uppercaseChar()?.toString() ?: "?",
                    status = TaskStatus.fromWire(a.status) ?: TaskStatus.Assigned,
                    notificationOutcome = a.notificationOutcome,
                    notificationSkipReason = a.notificationSkipReason,
                )
            },
            allowedTransitions = transitions.allowedTransitions(current).toList(),
            creatorId = task.creatorId,
            parentTaskId = task.parentTaskId,
        )
    }

    /**
     * projects-l34g: mirror frontend's `(isAssignee || isCreator) && !isTerminal`
     * gate. `locked` is also excluded — it sits outside the terminal set in
     * TASK_FLOW.md but still blocks new actions on the row, matching the
     * frontend's `removalEligible` carve-out.
     */
    private fun TaskWithAssignees?.canCreateSubtask(viewerId: String?): Boolean {
        if (this == null || viewerId == null) return false
        if (task.status in TERMINAL_STATUSES) return false
        if (task.creatorId == viewerId) return true
        return assignees.any { it.userId == viewerId }
    }

    /**
     * projects-q7t9.3: composer is gated to assignees while task is in_progress.
     * Mirrors backend `_is_executor + status === IN_PROGRESS` check.
     */
    /**
     * projects-2jnn.5: viewer can post on the thread iff they're a participant.
     * Mirrors backend `_can_access_task_comments` for non-super-admin callers
     * (creator OR assignee). Non-participant super admins bypass the gate
     * server-side; the platform treats them as read-only here, which is fine
     * since hokimiyat super admins won't be on the platform app in v1.
     */
    private fun TaskWithAssignees?.canPostComment(
        viewerId: String?,
        viewerRole: String?,
    ): Boolean {
        if (this == null) return false
        if (viewerRole == ROLE_SUPER_ADMIN) return true
        if (viewerId == null) return false
        if (task.creatorId == viewerId) return true
        return assignees.any { it.userId == viewerId }
    }

    private fun TaskWithAssignees?.canSubmitResponse(viewerId: String?): Boolean {
        if (this == null || viewerId == null) return false
        if (task.status != "in_progress") return false
        return assignees.any { it.userId == viewerId }
    }

    private companion object {
        const val ARG_ID = "id"
        const val STOP_TIMEOUT_MS = 5_000L
        const val REASON_MIN_LEN = 3
        const val ROLE_SUPER_ADMIN = "super_admin"
        val TERMINAL_STATUSES = setOf("completed", "cancelled", "archived")
    }
}

private fun parseInstantOrNull(raw: String): java.time.Instant? = try {
    java.time.Instant.parse(raw)
} catch (_: DateTimeParseException) {
    null
}
