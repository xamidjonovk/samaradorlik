package uz.hokimiyat.feature.kanban.ui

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
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.database.entity.TaskWithAssignees
import uz.hokimiyat.feature.kanban.domain.DEFAULT_VIEW_CONFIG
import uz.hokimiyat.feature.kanban.domain.KANBAN_COLUMNS
import uz.hokimiyat.feature.kanban.domain.KanbanCard
import uz.hokimiyat.feature.kanban.domain.applyFilters
import uz.hokimiyat.feature.kanban.domain.sortTasks
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskTransitionsUseCase
import uz.hokimiyat.feature.tasks.domain.TaskType

@HiltViewModel
class KanbanViewModel @Inject constructor(
    private val taskRepository: TaskRepository,
    private val transitions: TaskTransitionsUseCase,
) : ViewModel() {

    private val cachedAggregate = MutableStateFlow<List<TaskWithAssignees>?>(null)
    private val _isRefreshing = MutableStateFlow(false)
    private val _error = MutableStateFlow<AppError?>(null)
    private val _moveError = MutableStateFlow<KanbanMoveError?>(null)

    init {
        // Single hot subscription to the same Room-backed feed the list screen
        // uses. WebSocket pushes (P10.x) flow through the DAO so kanban stays
        // current without an extra invalidation hop.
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

    val state: StateFlow<KanbanUiState> = combine(
        cachedAggregate,
        _isRefreshing,
        _error,
        _moveError,
    ) { aggregate, refreshing, error, moveError ->
        val raw = aggregate.orEmpty()
        val rawById = raw.associateBy { it.task.id }
        val cards = raw.map { it.toDomainCard() }
        val filtered = applyFilters(cards, DEFAULT_VIEW_CONFIG)
        val byStatus = filtered.groupBy { it.status }
        val columns = KANBAN_COLUMNS.map { status ->
            KanbanColumn(
                status = status,
                cards = sortTasks(byStatus[status].orEmpty(), DEFAULT_VIEW_CONFIG.sort)
                    .map { card ->
                        val agg = rawById[card.id]
                        val assignees = agg?.assignees.orEmpty().map { a ->
                            KanbanAssigneeChip(
                                userId = a.userId,
                                initial = a.fullName.firstOrNull()
                                    ?.uppercaseChar()
                                    ?.toString() ?: "?",
                            )
                        }
                        card.toUiCard(
                            assignees = assignees,
                            activeBlockerCount = agg?.task?.activeBlockerCount ?: 0,
                        )
                    },
            )
        }
        KanbanUiState(
            columns = columns,
            isLoading = aggregate == null && error == null,
            isRefreshing = refreshing,
            error = error,
            moveError = moveError,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
        initialValue = KanbanUiState(),
    )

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

    /**
     * Drag-drop handler. Gates illegal transitions client-side so the user
     * sees the rejection without a round-trip; transitions that need a reason
     * (overdue in/out) are surfaced as a soft error and routed through the
     * detail screen instead.
     */
    fun onCardDropped(taskId: String, target: TaskStatus) {
        val card = cachedAggregate.value
            ?.firstOrNull { it.task.id == taskId }
            ?: return
        val from = TaskStatus.fromWire(card.task.status) ?: return
        if (from == target) return
        if (!transitions.canTransition(from, target) || transitions.needsReason(from, target)) {
            _moveError.value = KanbanMoveError.IllegalTransition
            return
        }
        viewModelScope.launch {
            taskRepository.updateStatus(id = taskId, wireStatus = target.wire)
                .onSuccess { _moveError.value = null }
                .onFailure { err -> _moveError.value = KanbanMoveError.Server(err) }
        }
    }

    fun dismissMoveError() {
        _moveError.value = null
    }

    private companion object {
        const val STOP_TIMEOUT_MS = 5_000L
    }
}

private fun TaskWithAssignees.toDomainCard(): KanbanCard = KanbanCard(
    id = task.id,
    title = task.title,
    description = task.description,
    status = TaskStatus.fromWire(task.status) ?: TaskStatus.Created,
    priority = TaskPriority.fromWire(task.priority) ?: TaskPriority.Medium,
    type = TaskType.fromWire(task.type) ?: TaskType.Simple,
    deadline = task.deadline,
    createdAt = task.createdAt,
    assigneeIds = assignees.map { it.userId },
)

private fun KanbanCard.toUiCard(
    assignees: List<KanbanAssigneeChip>,
    activeBlockerCount: Int,
): KanbanUiCard = KanbanUiCard(
    id = id,
    title = title,
    status = status,
    priority = priority,
    type = type,
    deadline = deadline,
    activeBlockerCount = activeBlockerCount,
    assignees = assignees,
)
