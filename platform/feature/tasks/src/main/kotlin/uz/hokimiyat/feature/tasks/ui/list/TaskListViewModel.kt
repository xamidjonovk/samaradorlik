package uz.hokimiyat.feature.tasks.ui.list

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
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

@OptIn(FlowPreview::class)
@HiltViewModel
class TaskListViewModel @Inject constructor(
    private val taskRepository: TaskRepository,
    authRepository: AuthRepository,
) : ViewModel() {

    // projects-wtrk: surface the signed-in user id so list rows can be tagged
    // inbound/outgoing relative to the viewer.
    private val currentUserId: StateFlow<String?> = authRepository.userIdFlow
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    private val _statusFilter = MutableStateFlow<TaskStatus?>(null)
    private val _priorityFilter = MutableStateFlow<TaskPriority?>(null)
    private val _searchQueryRaw = MutableStateFlow("")
    private val _isRefreshing = MutableStateFlow(false)
    private val _error = MutableStateFlow<AppError?>(null)

    private val cachedAggregate = MutableStateFlow<List<TaskWithAssignees>?>(null)

    init {
        // Single hot subscription to the repo Flow — cache snapshot updates
        // arrive whether the user reopens the screen or a WebSocket push
        // mutates Room (P10.x). Failures populate the soft-error banner but
        // never blank the cached list.
        taskRepository.observeAllWithAssignees()
            .onEach { result ->
                when (result) {
                    is Result.Success -> {
                        cachedAggregate.value = result.data
                        _error.value = null
                    }
                    is Result.Failure -> {
                        _error.value = result.error
                    }
                }
                _isRefreshing.value = false
            }
            .launchIn(viewModelScope)
    }

    val state: StateFlow<TaskListUiState> = combine(
        cachedAggregate,
        _statusFilter,
        _priorityFilter,
        _searchQueryRaw.debounce(SEARCH_DEBOUNCE_MS),
        combine(_isRefreshing, _error, currentUserId) { refreshing, err, uid ->
            Triple(refreshing, err, uid)
        },
    ) { aggregate, status, priority, search, refreshErrUser ->
        val (refreshing, error, viewerId) = refreshErrUser
        val raw = aggregate.orEmpty()
        val items = raw
            .filter { withAssignees ->
                val task = withAssignees.task
                val statusOk = status == null || task.status == status.wire
                val priorityOk = priority == null || task.priority == priority.wire
                val searchOk = search.isBlank() ||
                    task.title.contains(search.trim(), ignoreCase = true)
                statusOk && priorityOk && searchOk
            }
            .map { it.toListItem(viewerId) }
            .sortedWith(deadlineThenPriorityComparator)
        TaskListUiState(
            items = items,
            total = raw.size,
            statusFilter = status,
            priorityFilter = priority,
            searchQuery = search,
            isLoading = aggregate == null && error == null,
            isRefreshing = refreshing,
            error = error,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
        initialValue = TaskListUiState(),
    )

    fun onStatusFilter(status: TaskStatus?) = _statusFilter.update { status }

    fun onPriorityFilter(priority: TaskPriority?) = _priorityFilter.update { priority }

    fun onSearchQueryChange(value: String) = _searchQueryRaw.update { value }

    fun refresh() {
        if (_isRefreshing.value) return
        _isRefreshing.value = true
        viewModelScope.launch {
            taskRepository.refresh()
                .onSuccess { _error.value = null }
                .onFailure { _error.value = it }
            _isRefreshing.value = false
        }
    }

    private companion object {
        const val SEARCH_DEBOUNCE_MS = 250L
        const val STOP_TIMEOUT_MS = 5_000L

        // Earliest deadline first; nulls last; tie-break by priority order
        // (high < medium < low) — matches mobile/app/tasks/index.tsx.
        val deadlineThenPriorityComparator = Comparator<TaskListItem> { a, b ->
            val av = a.deadline?.toEpochMilli() ?: Long.MAX_VALUE
            val bv = b.deadline?.toEpochMilli() ?: Long.MAX_VALUE
            when {
                av != bv -> av.compareTo(bv)
                else -> a.priority.order.compareTo(b.priority.order)
            }
        }
    }
}

private fun TaskWithAssignees.toListItem(viewerId: String?): TaskListItem {
    val isAssignee = viewerId != null && assignees.any { it.userId == viewerId }
    val isCreator = viewerId != null && task.creatorId == viewerId
    val direction = when {
        isAssignee && isCreator -> TaskDirection.Self
        isAssignee -> TaskDirection.Inbound
        isCreator -> TaskDirection.Outgoing
        else -> TaskDirection.None
    }
    return TaskListItem(
        id = task.id,
        title = task.title,
        status = TaskStatus.fromWire(task.status) ?: TaskStatus.Created,
        priority = TaskPriority.fromWire(task.priority) ?: TaskPriority.Medium,
        deadline = task.deadline,
        activeBlockerCount = task.activeBlockerCount,
        flags = task.activeFlags.mapNotNull(TaskFlag::fromWire),
        assignees = assignees.map { a ->
            TaskAssigneeChip(
                userId = a.userId,
                initial = a.fullName.firstOrNull()?.uppercaseChar()?.toString() ?: "?",
            )
        },
        direction = direction,
    )
}
