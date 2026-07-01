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
import kotlinx.coroutines.flow.flow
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
import uz.hokimiyat.core.datastore.preferences.AppPreferences
import uz.hokimiyat.feature.tasks.domain.TaskFlag
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus
import java.time.Instant
import java.time.format.DateTimeParseException

@OptIn(FlowPreview::class)
@HiltViewModel
class TaskListViewModel @Inject constructor(
    private val taskRepository: TaskRepository,
    private val appPreferences: AppPreferences,
    authRepository: AuthRepository,
) : ViewModel() {

    // projects-wtrk: surface the signed-in user id so list rows can be tagged
    // inbound/outgoing relative to the viewer.
    private val currentUserId: StateFlow<String?> = authRepository.userIdFlow
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    // Voicely M1 greeting header source. Resolved once from the cached session;
    // first name for "Salom, {name} 👋" + a 1–2 char monogram for the avatar.
    private val profile: StateFlow<Profile> = flow {
        val user = authRepository.currentUser()
        val full = user?.fullName?.trim().orEmpty()
        val parts = full.split(Regex("\\s+")).filter { it.isNotBlank() }
        val first = parts.firstOrNull().orEmpty()
        val initial = when {
            parts.size >= 2 -> "${parts[0].first()}${parts[1].first()}".uppercase()
            first.isNotEmpty() -> first.first().uppercase()
            else -> ""
        }
        emit(Profile(name = first, initial = initial))
    }.stateIn(viewModelScope, SharingStarted.Eagerly, Profile())

    private val _statusFilter = MutableStateFlow<TaskStatus?>(null)
    private val _priorityFilter = MutableStateFlow<TaskPriority?>(null)
    private val _searchQueryRaw = MutableStateFlow("")
    private val _isRefreshing = MutableStateFlow(false)
    private val _error = MutableStateFlow<AppError?>(null)

    private val cachedAggregate = MutableStateFlow<List<TaskWithAssignees>?>(null)
    private val seenAt: StateFlow<Map<String, String>> = appPreferences.taskCommentSeen
        .stateIn(viewModelScope, SharingStarted.Eagerly, emptyMap())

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
        // Emit BOTH the raw (immediate) query and a debounced copy. The text
        // field is bound to the raw value so typing/deleting is never lagged or
        // corrupted; only the *filtering* uses the debounced value. Binding the
        // field to the debounced stream made edits (esp. fast deletes) misbehave.
        combine(_searchQueryRaw, _searchQueryRaw.debounce(SEARCH_DEBOUNCE_MS)) { rawQ, debQ ->
            rawQ to debQ
        },
        combine(_isRefreshing, _error, currentUserId, seenAt, profile) { refreshing, err, uid, seen, prof ->
            FilterMeta(refreshing, err, uid, seen, prof)
        },
    ) { aggregate, status, priority, search, meta ->
        val (rawQuery, debouncedQuery) = search
        val raw = aggregate.orEmpty()
        val items = raw
            .filter { withAssignees ->
                val task = withAssignees.task
                val statusOk = status == null || task.status == status.wire
                val priorityOk = priority == null || task.priority == priority.wire
                val searchOk = debouncedQuery.isBlank() ||
                    task.title.contains(debouncedQuery.trim(), ignoreCase = true)
                statusOk && priorityOk && searchOk
            }
            .map { it.toListItem(meta.viewerId) }
            .sortedWith(deadlineThenPriorityComparator)
        val unread = items
            .asSequence()
            .filter { it.commentCount > 0 && it.lastCommentAt != null }
            .filter { item ->
                val lastSeen = meta.seen[item.id]?.let(::parseInstantOrNull)
                lastSeen == null || item.lastCommentAt!!.isAfter(lastSeen)
            }
            .map { it.id }
            .toSet()
        TaskListUiState(
            items = items,
            total = raw.size,
            statusFilter = status,
            priorityFilter = priority,
            searchQuery = rawQuery,
            isLoading = aggregate == null && meta.error == null,
            isRefreshing = meta.refreshing,
            error = meta.error,
            unreadCommentTaskIds = unread,
            greetingName = meta.profile.name,
            avatarInitial = meta.profile.initial,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
        initialValue = TaskListUiState(),
    )

    fun onStatusFilter(status: TaskStatus?) = _statusFilter.update { status }

    fun onPriorityFilter(priority: TaskPriority?) = _priorityFilter.update { priority }

    fun onSearchQueryChange(value: String) = _searchQueryRaw.update { value }

    /**
     * projects-raq5: clear the unread-comment dot for [taskId]. Called when
     * the user opens TaskDetail — `lastCommentAt` is the row's currently-known
     * timestamp so any newer comments arriving afterward still surface.
     */
    fun onTaskOpened(taskId: String, lastCommentAt: Instant?) {
        if (lastCommentAt == null) return
        viewModelScope.launch {
            appPreferences.markTaskCommentSeen(taskId, lastCommentAt.toString())
        }
    }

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

    private data class FilterMeta(
        val refreshing: Boolean,
        val error: AppError?,
        val viewerId: String?,
        val seen: Map<String, String>,
        val profile: Profile,
    )

    private data class Profile(
        val name: String = "",
        val initial: String = "",
    )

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

private fun parseInstantOrNull(raw: String): Instant? = try {
    Instant.parse(raw)
} catch (_: DateTimeParseException) {
    null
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
        commentCount = task.commentCount,
        lastCommentAt = task.lastCommentAt,
    )
}
