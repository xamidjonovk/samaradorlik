package uz.hokimiyat.feature.tasks.ui.create

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import java.time.Instant
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.data.repository.UserRepository
import uz.hokimiyat.core.network.api.TaskCreateBody
import uz.hokimiyat.core.network.api.UserDto
import uz.hokimiyat.feature.tasks.domain.TaskPriority

@HiltViewModel
class TaskNewViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val taskRepository: TaskRepository,
    private val userRepository: UserRepository,
    private val authRepository: AuthRepository,
) : ViewModel() {

    // projects-l34g: nav arg from `Route.TaskNew(parentTaskId)`. Non-null
    // means the form is creating a sub-task; the id flows into the create
    // payload as `parent_task_id`.
    private val parentTaskId: String? = savedStateHandle.get<String>(ARG_PARENT_TASK_ID)

    private val _state = MutableStateFlow(
        TaskNewUiState(isLoadingUsers = true, parentTaskId = parentTaskId),
    )
    val state: StateFlow<TaskNewUiState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            val role = authRepository.currentUser()?.role
            if (role == null || role !in TASK_CREATE_ROLES) {
                _state.update { it.copy(isLoadingUsers = false, forbidden = true) }
                return@launch
            }
            loadParentDeadline()
            loadUsers()
        }
    }

    /**
     * samaradorlik-wnk — when creating a sub-task, fetch the parent's deadline
     * so presets can be clamped to the parent window. Best-effort: a fetch
     * failure just leaves [TaskNewUiState.parentDeadline] null (no clamp), so
     * the backend stays the final authority.
     */
    private suspend fun loadParentDeadline() {
        val pid = parentTaskId ?: return
        taskRepository.fetchDeadline(pid).onSuccess { deadline ->
            _state.update { it.copy(parentDeadline = deadline) }
        }
    }

    private suspend fun loadUsers() {
        _state.update { it.copy(isLoadingUsers = true, usersError = null) }
        // projects-o9i1: assignee options gated by admin task-flow policy.
        userRepository.listAssignable()
            .onSuccess { users ->
                _state.update {
                    it.copy(
                        isLoadingUsers = false,
                        usersError = null,
                        assignees = users.toPickerItems(),
                    )
                }
            }
            .onFailure { err ->
                _state.update {
                    it.copy(isLoadingUsers = false, usersError = err)
                }
            }
    }

    fun onTitleChanged(value: String) {
        _state.update { it.copy(title = value, titleError = null, submitError = null) }
    }

    fun onDescriptionChanged(value: String) {
        _state.update { it.copy(description = value) }
    }

    fun onPriorityChanged(priority: TaskPriority) {
        _state.update { it.copy(priority = priority) }
    }

    fun onDeadlinePresetChanged(preset: DeadlinePreset) {
        // Custom is driven by onDeadlineCustomChanged (the date+time picker),
        // not by a preset instant — ignore a bare Custom tap here.
        if (preset == DeadlinePreset.Custom) return
        val (clamped, exceeded) = clampToParent(preset.toInstant())
        _state.update {
            it.copy(
                deadlinePreset = preset,
                deadline = clamped,
                deadlineError = DeadlineError.ExceedsParent.takeIf { exceeded },
            )
        }
    }

    /**
     * Exact date + time chosen via the Material date/time pickers. Sets the
     * preset to [DeadlinePreset.Custom] and stores the resolved UTC instant so
     * the submit path serializes it verbatim (ISO_INSTANT, offset-correct).
     */
    fun onDeadlineCustomChanged(instant: Instant) {
        val (clamped, exceeded) = clampToParent(instant)
        _state.update {
            it.copy(
                deadlinePreset = DeadlinePreset.Custom,
                deadline = clamped,
                deadlineError = DeadlineError.ExceedsParent.takeIf { exceeded },
            )
        }
    }

    /**
     * samaradorlik-wnk — clamp a chosen deadline to the parent task's window.
     * Returns the clamped instant plus whether clamping occurred (so the UI
     * can surface a friendly notice). No-op when there is no parent deadline
     * or the choice already fits.
     */
    private fun clampToParent(chosen: Instant?): Pair<Instant?, Boolean> {
        val parent = _state.value.parentDeadline ?: return chosen to false
        if (chosen == null) return null to false
        return if (chosen.isAfter(parent)) parent to true else chosen to false
    }

    fun onAssigneeSearchChanged(value: String) {
        _state.update { it.copy(assigneeSearch = value) }
    }

    fun onAssigneeToggled(userId: String) {
        _state.update {
            val next = it.selectedAssigneeIds.toMutableSet().apply {
                if (!add(userId)) remove(userId)
            }
            it.copy(selectedAssigneeIds = next, assigneeError = null, submitError = null)
        }
    }

    fun retryLoadUsers() {
        viewModelScope.launch { loadUsers() }
    }

    /**
     * Validate, fire `POST /tasks`. Sets [TaskNewUiState.createdTaskId] on
     * success so the route can navigate to `Route.TaskDetail`. Field-level
     * errors land in [TaskNewUiState.titleError] / [assigneeError]; the
     * server's rejection message lands in [submitError].
     */
    fun submit() {
        val current = _state.value
        if (current.isSubmitting || current.forbidden) return

        val titleTrim = current.title.trim()
        val titleError = TitleError.TooShort.takeIf { titleTrim.length < TITLE_MIN_LEN }
        val assigneeError = AssigneeError.Empty.takeIf { current.selectedAssigneeIds.isEmpty() }
        if (titleError != null || assigneeError != null) {
            _state.update {
                it.copy(titleError = titleError, assigneeError = assigneeError)
            }
            return
        }

        val body = TaskCreateBody(
            title = titleTrim,
            description = current.description.trim().ifBlank { null },
            priority = current.priority.wire,
            assigneeIds = current.selectedAssigneeIds.toList(),
            deadline = current.deadline?.let { ISO_FMT.format(it) },
            parentTaskId = current.parentTaskId,
        )

        _state.update { it.copy(isSubmitting = true, submitError = null) }
        viewModelScope.launch {
            taskRepository.create(body)
                .onSuccess { id ->
                    _state.update { it.copy(isSubmitting = false, createdTaskId = id) }
                }
                .onFailure { err ->
                    _state.update { it.copy(isSubmitting = false, submitError = err) }
                }
        }
    }

    /** Called by the route after consuming [TaskNewUiState.createdTaskId]. */
    fun onNavigationConsumed() {
        _state.update { it.copy(createdTaskId = null) }
    }

    private fun List<UserDto>.toPickerItems(): List<UserPickerItem> = map { dto ->
        UserPickerItem(
            id = dto.id,
            fullName = dto.fullName,
            email = dto.email,
            role = dto.role,
        )
    }.sortedBy { it.fullName.lowercase() }

    /**
     * Mirror `deadlineFromPreset` in mobile/app/tasks/new.tsx — anchor the
     * deadline at 18:00 local time so the user doesn't get a confusing
     * "due in 3h" when they meant "by end of day". `Today` rolls forward
     * an hour if 18:00 has already passed.
     */
    private fun DeadlinePreset.toInstant(): Instant? {
        if (this == DeadlinePreset.None) return null
        val zone = ZoneId.systemDefault()
        var dt = Instant.now().atZone(zone).with(LocalTime.of(EOD_HOUR, 0))
        when (this) {
            // Custom is set via onDeadlineCustomChanged, never resolved here.
            DeadlinePreset.None, DeadlinePreset.Custom -> return null
            DeadlinePreset.Today -> {
                if (!dt.toInstant().isAfter(Instant.now())) {
                    dt = Instant.now().atZone(zone).plusHours(1).withMinute(0).withSecond(0)
                }
            }
            DeadlinePreset.Tomorrow -> dt = dt.plusDays(1)
            DeadlinePreset.Plus3 -> dt = dt.plusDays(3)
            DeadlinePreset.Plus7 -> dt = dt.plusDays(7)
        }
        return dt.toInstant()
    }

    private companion object {
        val TASK_CREATE_ROLES = setOf("super_admin", "rahbar", "bolim_boshlighi")
        const val TITLE_MIN_LEN = 3
        const val EOD_HOUR = 18
        const val ARG_PARENT_TASK_ID = "parentTaskId"
        val ISO_FMT: DateTimeFormatter = DateTimeFormatter.ISO_INSTANT
    }
}
