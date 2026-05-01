package uz.hokimiyat.feature.tasks.ui.detail

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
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
) : ViewModel() {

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
        ),
    ) { values ->
        @Suppress("UNCHECKED_CAST")
        TaskDetailUiState(
            task = (values[0] as TaskWithAssignees?)?.toModel(),
            isLoading = (values[1] as Boolean) && values[0] == null,
            isRefreshing = values[2] as Boolean,
            error = values[3] as AppError?,
            transition = values[4] as PendingTransition?,
            transitionError = values[5] as AppError?,
            ancestors = values[6] as List<TaskAncestorModel>,
            children = values[7] as List<TaskChildModel>,
            lastRejection = values[8] as TaskRejectionModel?,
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
     * Stage a status change. Transitions that need a reason (overdue in/out)
     * stay pending until [submitTransition] — the screen renders the reason
     * field. Silent transitions fire immediately.
     */
    fun onTransitionRequested(to: TaskStatus) {
        val current = cached.value?.task?.status?.let(TaskStatus::fromWire) ?: return
        if (!transitions.canTransition(current, to)) return
        _transitionError.value = null
        if (transitions.needsReason(current, to)) {
            _transition.update { PendingTransition(to = to, needsReason = true) }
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
     * Submit a pending reason-bearing transition. No-op if the user hasn't
     * typed enough text — the screen disables the button at the same
     * threshold so this is just defence in depth.
     */
    fun submitTransition() {
        val pending = _transition.value ?: return
        if (pending.needsReason && pending.reason.trim().length < REASON_MIN_LEN) return
        if (pending.isSubmitting) return
        fireTransition(to = pending.to, reason = pending.reason.trim())
    }

    private fun fireTransition(to: TaskStatus, reason: String?) {
        _transition.update { it?.copy(isSubmitting = true) ?: PendingTransition(to = to, needsReason = false, isSubmitting = true) }
        viewModelScope.launch {
            taskRepository.updateStatus(
                id = taskId,
                wireStatus = to.wire,
                overdueReason = reason,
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

    private companion object {
        const val ARG_ID = "id"
        const val STOP_TIMEOUT_MS = 5_000L
        const val REASON_MIN_LEN = 3
    }
}
