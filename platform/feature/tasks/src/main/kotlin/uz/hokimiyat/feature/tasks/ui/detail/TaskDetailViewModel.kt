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
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.database.entity.TaskWithAssignees
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskTransitionsUseCase

@HiltViewModel
class TaskDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val taskRepository: TaskRepository,
    private val transitions: TaskTransitionsUseCase,
    authRepository: AuthRepository,
    @ApplicationContext private val appContext: Context,
) : ViewModel() {

    // projects-l34g: signed-in user id drives the subtask-create gate
    // (creator or assignee + non-terminal status). Eager hot value so the
    // first state emission has a viewer rather than null.
    private val viewerId: StateFlow<String?> = authRepository.userIdFlow
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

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
        ),
    ) { values ->
        @Suppress("UNCHECKED_CAST")
        val cachedRow = values[0] as TaskWithAssignees?
        val viewer = values[9] as String?
        TaskDetailUiState(
            task = cachedRow?.toModel(),
            isLoading = (values[1] as Boolean) && values[0] == null,
            isRefreshing = values[2] as Boolean,
            error = values[3] as AppError?,
            transition = values[4] as PendingTransition?,
            transitionError = values[5] as AppError?,
            ancestors = values[6] as List<TaskAncestorModel>,
            children = values[7] as List<TaskChildModel>,
            lastRejection = values[8] as TaskRejectionModel?,
            canCreateSubtask = cachedRow.canCreateSubtask(viewer),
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
            _isRefreshing.value = false
        }
    }

    /**
     * Stage a status change. Transitions that need a reason stay pending
     * until [submitTransition] — the screen renders the reason field.
     * Send-for-review opens the comment + file form (projects-f9cv); both
     * fields are optional but uploads happen before the transition fires.
     * Silent transitions fire immediately.
     */
    fun onTransitionRequested(to: TaskStatus) {
        val current = cached.value?.task?.status?.let(TaskStatus::fromWire) ?: return
        if (!transitions.canTransition(current, to)) return
        _transitionError.value = null
        when {
            transitions.needsReason(current, to) ->
                _transition.update { PendingTransition(to = to, kind = TransitionFormKind.Reason) }
            transitions.needsReviewSubmission(current, to) ->
                _transition.update { PendingTransition(to = to, kind = TransitionFormKind.Review) }
            else -> fireTransition(to = to, reason = null, comment = null, attachmentIds = emptyList())
        }
    }

    fun onReasonChanged(reason: String) {
        _transition.update { it?.copy(reason = reason) }
    }

    fun onCommentChanged(comment: String) {
        _transition.update { it?.copy(comment = comment) }
    }

    /**
     * projects-f9cv — files queued from the system picker. Resolved here so
     * the screen only forwards opaque [Uri] strings; metadata feeds the chip
     * row without re-querying the resolver on each recomposition.
     */
    fun onFilesPicked(uris: List<Uri>) {
        if (uris.isEmpty()) return
        val resolved = uris.mapNotNull { uri -> resolveFileMeta(uri) }
        if (resolved.isEmpty()) return
        _transition.update { current ->
            val pending = current ?: PendingTransition(
                to = TaskStatus.InReview,
                kind = TransitionFormKind.Review,
            )
            // Dedupe by uri so re-picking the same file is a no-op.
            val existing = pending.pendingFiles.map { it.uri }.toSet()
            pending.copy(pendingFiles = pending.pendingFiles + resolved.filter { it.uri !in existing })
        }
    }

    fun onFileRemoved(uri: String) {
        _transition.update { current ->
            current?.copy(pendingFiles = current.pendingFiles.filterNot { it.uri == uri })
        }
    }

    fun onTransitionCancel() {
        _transition.value = null
        _transitionError.value = null
    }

    /**
     * Submit a pending transition. The flow depends on [PendingTransition.kind]:
     *  - Reason: validates ≥3 chars then fires the status mutation.
     *  - Review (projects-f9cv): uploads each pending file in order, collects
     *    the persisted ids, then fires the status mutation with comment +
     *    attachment ids. Upload failure aborts the submission and surfaces
     *    the error; already-uploaded ids stay so a retry doesn't double-upload.
     */
    fun submitTransition() {
        val pending = _transition.value ?: return
        if (pending.isSubmitting) return
        when (pending.kind) {
            TransitionFormKind.Reason -> {
                if (pending.reason.trim().length < REASON_MIN_LEN) return
                fireTransition(
                    to = pending.to,
                    reason = pending.reason.trim(),
                    comment = null,
                    attachmentIds = emptyList(),
                )
            }
            TransitionFormKind.Review -> submitReviewSubmission(pending)
            TransitionFormKind.None -> Unit
        }
    }

    private fun submitReviewSubmission(pending: PendingTransition) {
        _transition.update { it?.copy(isSubmitting = true) }
        viewModelScope.launch {
            val collected = pending.uploadedAttachmentIds.toMutableList()
            for (file in pending.pendingFiles) {
                val bytes = readBytes(file.uri) ?: run {
                    _transitionError.value = AppError.Unknown(message = "Faylni o'qib bo'lmadi")
                    _transition.update { it?.copy(isSubmitting = false) }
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
                        // Drop the uploaded file from the queue so a retry
                        // resumes from where it failed instead of replaying.
                        _transition.update { cur ->
                            cur?.copy(
                                pendingFiles = cur.pendingFiles.filterNot { it.uri == file.uri },
                                uploadedAttachmentIds = collected.toList(),
                            )
                        }
                    }
                    is Result.Failure -> {
                        _transitionError.value = result.error
                        _transition.update { it?.copy(isSubmitting = false) }
                        return@launch
                    }
                }
            }
            taskRepository.updateStatus(
                id = taskId,
                wireStatus = pending.to.wire,
                overdueReason = null,
                comment = pending.comment.trim().takeIf { it.isNotBlank() },
                attachmentIds = collected,
            )
                .onSuccess {
                    _transition.value = null
                    _transitionError.value = null
                }
                .onFailure { err ->
                    _transitionError.value = err
                    _transition.update { it?.copy(isSubmitting = false) }
                }
        }
    }

    private fun fireTransition(
        to: TaskStatus,
        reason: String?,
        comment: String?,
        attachmentIds: List<String>,
    ) {
        _transition.update {
            it?.copy(isSubmitting = true)
                ?: PendingTransition(to = to, kind = TransitionFormKind.None, isSubmitting = true)
        }
        viewModelScope.launch {
            taskRepository.updateStatus(
                id = taskId,
                wireStatus = to.wire,
                overdueReason = reason,
                comment = comment,
                attachmentIds = attachmentIds,
            )
                .onSuccess {
                    _transition.value = null
                    _transitionError.value = null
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
            deadline = task.deadline,
            activeBlockerCount = task.activeBlockerCount,
            flags = task.activeFlags.mapNotNull(TaskFlag::fromWire),
            overdueReason = task.overdueReason?.takeIf { it.isNotBlank() },
            tags = task.tags,
            createdAt = task.createdAt,
            completedAt = task.completedAt,
            assignees = assignees.map { a ->
                TaskDetailAssignee(
                    userId = a.userId,
                    fullName = a.fullName,
                    email = a.email,
                    isResponsible = a.isResponsible,
                    initial = a.fullName.firstOrNull()?.uppercaseChar()?.toString() ?: "?",
                )
            },
            allowedTransitions = transitions.allowedTransitions(current).toList(),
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

    private companion object {
        const val ARG_ID = "id"
        const val STOP_TIMEOUT_MS = 5_000L
        const val REASON_MIN_LEN = 3
        val TERMINAL_STATUSES = setOf("completed", "cancelled", "archived")
    }
}
