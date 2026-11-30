package uz.hokimiyat.feature.dashboard.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.data.repository.dashboard.DashboardRepository
import uz.hokimiyat.core.data.repository.dashboard.DashboardSummary as DataSummary
import uz.hokimiyat.core.data.repository.dashboard.DashboardTaskRow
import uz.hokimiyat.core.data.repository.dashboard.StatusBucket as DataStatusBucket
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus

@HiltViewModel
class DashboardViewModel @Inject constructor(
    private val dashboardRepository: DashboardRepository,
    private val taskRepository: TaskRepository,
    private val authRepository: AuthRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(DashboardUiState())
    val state: StateFlow<DashboardUiState> = _state.asStateFlow()

    init {
        // Greeting comes from the cached AuthUser — fire-and-forget; if the
        // session JSON is missing we just skip the subtitle.
        viewModelScope.launch {
            authRepository.currentUser()?.fullName?.let { name ->
                _state.update { it.copy(greetingName = name) }
            }
        }

        // Hot subscription so a WS-driven Room update (P10.2) re-aggregates
        // the dashboard without a screen-side refetch. Failures populate the
        // banner but never blank the cached numbers.
        dashboardRepository.observeSummary()
            .onEach { result ->
                when (result) {
                    is Result.Success -> _state.update {
                        it.copy(
                            summary = result.data.toUi(),
                            isLoading = false,
                            isRefreshing = false,
                            error = null,
                        )
                    }
                    is Result.Failure -> _state.update {
                        it.copy(
                            isLoading = false,
                            isRefreshing = false,
                            error = result.error,
                        )
                    }
                }
            }
            .launchIn(viewModelScope)
    }

    fun refresh() {
        if (_state.value.isRefreshing) return
        _state.update { it.copy(isRefreshing = true) }
        viewModelScope.launch {
            taskRepository.refresh()
                .onSuccess { _state.update { it.copy(error = null) } }
                .onFailure { err -> _state.update { it.copy(error = err) } }
            _state.update { it.copy(isRefreshing = false) }
        }
    }
}

private fun DataSummary.toUi(): DashboardSummary = DashboardSummary(
    total = total,
    inProgress = inProgress,
    overdue = overdue,
    done = done,
    blocker = blocker,
    completionRate = completionRate,
    statusDistribution = statusDistribution.mapNotNull { it.toUi() },
    urgent = urgent.map { it.toUrgent() },
    overdueList = overdueList.mapNotNull { it.toOverdue() },
)

private fun DataStatusBucket.toUi(): StatusBucket? =
    TaskStatus.fromWire(status)?.let { StatusBucket(it, value) }

private fun DashboardTaskRow.toUrgent(): UrgentTask = UrgentTask(
    id = id,
    title = title,
    deadline = deadline,
    primaryAssigneeName = primaryAssigneeName,
)

private fun DashboardTaskRow.toOverdue(): OverdueTask? {
    val typedPriority = TaskPriority.fromWire(priority) ?: return null
    return OverdueTask(
        id = id,
        title = title,
        priority = typedPriority,
        deadline = deadline,
        assigneeNamesJoined = assigneeNamesJoined,
    )
}
