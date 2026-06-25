package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.TaskRepository

/**
 * Drives the badge count on the Task List sub-tab. Counts tasks the current
 * user is *assigned to* but has not yet started — i.e. status `created` or
 * `assigned`, with the viewer in the assignees list and not the creator. The
 * count drops naturally as the user opens detail and the executor row flips
 * to `in_progress`, so no DataStore-backed "seen" set is needed for v1.
 */
@HiltViewModel
class TasksHomeViewModel @Inject constructor(
    taskRepository: TaskRepository,
    authRepository: AuthRepository,
) : ViewModel() {

    private val viewerId: StateFlow<String?> = authRepository.userIdFlow
        .stateIn(viewModelScope, SharingStarted.Eagerly, null)

    private val tasks = taskRepository.observeAllWithAssignees()
        .map { result ->
            when (result) {
                is Result.Success -> result.data
                is Result.Failure -> emptyList()
            }
        }

    val newTaskListBadge: StateFlow<Int> = combine(tasks, viewerId) { aggregate, uid ->
        if (uid == null) return@combine 0
        aggregate.count { wa ->
            val isAssignee = wa.assignees.any { it.userId == uid }
            val isCreator = wa.task.creatorId == uid
            val isFresh = wa.task.status in FRESH_STATUSES
            isAssignee && !isCreator && isFresh
        }
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
        initialValue = 0,
    )

    private companion object {
        const val STOP_TIMEOUT_MS = 5_000L
        val FRESH_STATUSES = setOf("created", "assigned")
    }
}
