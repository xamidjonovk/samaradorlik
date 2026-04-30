package uz.hokimiyat.feature.kanban.ui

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
import uz.hokimiyat.core.data.repository.KanbanViewRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.database.entity.TaskWithAssignees
import uz.hokimiyat.core.network.api.SavedViewDto
import uz.hokimiyat.feature.kanban.domain.KANBAN_COLUMNS
import uz.hokimiyat.feature.kanban.domain.KanbanCard
import uz.hokimiyat.feature.kanban.domain.KanbanSort
import uz.hokimiyat.feature.kanban.domain.KanbanViewConfig
import uz.hokimiyat.feature.kanban.domain.applyFilters
import uz.hokimiyat.feature.kanban.domain.normalizeViewConfig
import uz.hokimiyat.feature.kanban.domain.sortTasks
import uz.hokimiyat.feature.kanban.domain.toKanbanViewConfig
import uz.hokimiyat.feature.kanban.domain.toWireJson
import uz.hokimiyat.feature.kanban.domain.viewConfigEqual
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import uz.hokimiyat.feature.tasks.domain.TaskTransitionsUseCase
import uz.hokimiyat.feature.tasks.domain.TaskType

@OptIn(FlowPreview::class)
@HiltViewModel
class KanbanViewModel @Inject constructor(
    private val taskRepository: TaskRepository,
    private val kanbanViewRepository: KanbanViewRepository,
    private val transitions: TaskTransitionsUseCase,
) : ViewModel() {

    private val cachedAggregate = MutableStateFlow<List<TaskWithAssignees>?>(null)
    private val _isRefreshing = MutableStateFlow(false)
    private val _error = MutableStateFlow<AppError?>(null)
    private val _moveError = MutableStateFlow<KanbanMoveError?>(null)
    private val _saveError = MutableStateFlow<KanbanSaveError?>(null)

    private val _config = MutableStateFlow(KanbanViewConfig())
    private val _searchRaw = MutableStateFlow("")
    private val _savedViews = MutableStateFlow<List<SavedViewDto>>(emptyList())
    private val _activeViewId = MutableStateFlow<String?>(null)

    init {
        // Same hot subscription pattern as TaskListViewModel — Room is the
        // single source of truth; WebSocket pushes (P10.x) flow through the
        // DAO so kanban stays current without an extra invalidation hop.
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

        // Search field is debounced before it folds into [_config] so each
        // keystroke doesn't re-sort the whole board. 250ms matches list view.
        _searchRaw
            .debounce(SEARCH_DEBOUNCE_MS)
            .onEach { value ->
                _config.update { current ->
                    current.copy(filters = current.filters.copy(search = value))
                }
            }
            .launchIn(viewModelScope)

        loadSavedViews()
    }

    val state: StateFlow<KanbanUiState> = combine(
        cachedAggregate,
        _config,
        _savedViews,
        _activeViewId,
        _isRefreshing,
        _error,
        _moveError,
        _saveError,
    ) { values: Array<Any?> ->
        @Suppress("UNCHECKED_CAST")
        val aggregate = values[0] as List<TaskWithAssignees>?
        val config = values[1] as KanbanViewConfig
        @Suppress("UNCHECKED_CAST")
        val savedViews = values[2] as List<SavedViewDto>
        val activeViewId = values[3] as String?
        val refreshing = values[4] as Boolean
        val error = values[5] as AppError?
        val moveError = values[6] as KanbanMoveError?
        val saveError = values[7] as KanbanSaveError?

        val raw = aggregate.orEmpty()
        val rawById = raw.associateBy { it.task.id }
        val cards = raw.map { it.toDomainCard() }
        val normalized = normalizeViewConfig(config)
        val visibleStatuses = normalized.visibleColumns.toSet()
        val filtered = applyFilters(cards, normalized)
        val byStatus = filtered.groupBy { it.status }

        val columns = KANBAN_COLUMNS
            .filter { it in visibleStatuses }
            .map { status ->
                KanbanColumn(
                    status = status,
                    cards = sortTasks(byStatus[status].orEmpty(), normalized.sort)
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

        val activeView = savedViews.firstOrNull { it.id == activeViewId }
        val isDirty = activeView != null &&
            !viewConfigEqual(activeView.config.toKanbanViewConfig(), normalized)

        KanbanUiState(
            columns = columns,
            viewConfig = normalized,
            savedViews = savedViews.map { KanbanSavedView(id = it.id, name = it.name) },
            activeViewId = activeViewId,
            isDirty = isDirty,
            isLoading = aggregate == null && error == null,
            isRefreshing = refreshing,
            error = error,
            moveError = moveError,
            saveError = saveError,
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
        loadSavedViews()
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

    fun dismissSaveError() {
        _saveError.value = null
    }

    // ----- filter chip mutators ---------------------------------------------

    fun onSearchQueryChange(value: String) {
        _searchRaw.update { value }
    }

    fun onSortChange(sort: KanbanSort) {
        _config.update { it.copy(sort = sort) }
    }

    fun onPriorityFilter(priority: TaskPriority?) {
        _config.update { it.copy(filters = it.filters.copy(priority = priority)) }
    }

    fun onTypeFilter(type: TaskType?) {
        _config.update { it.copy(filters = it.filters.copy(type = type)) }
    }

    fun onToggleColumn(status: TaskStatus) {
        _config.update { current ->
            val next = if (status in current.visibleColumns) {
                current.visibleColumns - status
            } else {
                // Preserve canonical KANBAN_COLUMNS order when re-adding.
                KANBAN_COLUMNS.filter { it in current.visibleColumns + status }
            }
            // Empty visible_columns is recovered to the default in normalize;
            // gate here so the UI never enters that transient state.
            if (next.isEmpty()) current else current.copy(visibleColumns = next)
        }
    }

    fun onClearFilters() {
        _config.value = KanbanViewConfig()
        _searchRaw.value = ""
    }

    // ----- saved views ------------------------------------------------------

    fun applyView(viewId: String?) {
        if (viewId == null) {
            _activeViewId.value = null
            _config.value = KanbanViewConfig()
            _searchRaw.value = ""
            return
        }
        val view = _savedViews.value.firstOrNull { it.id == viewId } ?: return
        val parsed = view.config.toKanbanViewConfig()
        _activeViewId.value = view.id
        _config.value = parsed
        _searchRaw.value = parsed.filters.search
    }

    fun saveCurrentAsView(name: String) {
        val trimmed = name.trim()
        if (trimmed.isEmpty()) return
        viewModelScope.launch {
            kanbanViewRepository.create(
                name = trimmed,
                scope = SCOPE_KANBAN,
                config = normalizeViewConfig(_config.value).toWireJson(),
            )
                .onSuccess { dto ->
                    _savedViews.update { current -> current + dto }
                    _activeViewId.value = dto.id
                    _saveError.value = null
                }
                .onFailure { err ->
                    _saveError.value = if (err is AppError.Conflict) {
                        KanbanSaveError.Duplicate
                    } else {
                        KanbanSaveError.Other(err)
                    }
                }
        }
    }

    fun updateActiveView() {
        val activeId = _activeViewId.value ?: return
        viewModelScope.launch {
            kanbanViewRepository.update(
                id = activeId,
                config = normalizeViewConfig(_config.value).toWireJson(),
            )
                .onSuccess { dto ->
                    _savedViews.update { current ->
                        current.map { if (it.id == dto.id) dto else it }
                    }
                    _saveError.value = null
                }
                .onFailure { err ->
                    _saveError.value = if (err is AppError.Conflict) {
                        KanbanSaveError.Duplicate
                    } else {
                        KanbanSaveError.Other(err)
                    }
                }
        }
    }

    fun deleteView(viewId: String) {
        viewModelScope.launch {
            kanbanViewRepository.delete(viewId)
                .onSuccess {
                    _savedViews.update { current -> current.filterNot { it.id == viewId } }
                    if (_activeViewId.value == viewId) {
                        _activeViewId.value = null
                        _config.value = KanbanViewConfig()
                        _searchRaw.value = ""
                    }
                }
                .onFailure { err -> _saveError.value = KanbanSaveError.Other(err) }
        }
    }

    private fun loadSavedViews() {
        viewModelScope.launch {
            kanbanViewRepository.list(scope = SCOPE_KANBAN)
                .onSuccess { dtos -> _savedViews.value = dtos }
                .onFailure { /* silent — views are non-critical */ }
        }
    }

    private companion object {
        const val STOP_TIMEOUT_MS = 5_000L
        const val SEARCH_DEBOUNCE_MS = 250L
        const val SCOPE_KANBAN = "kanban"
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
    flags = task.activeFlags.mapNotNull(TaskFlag::fromWire),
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
    flags = flags,
    assignees = assignees,
)
