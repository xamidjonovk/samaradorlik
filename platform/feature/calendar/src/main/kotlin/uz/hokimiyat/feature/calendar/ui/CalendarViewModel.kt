package uz.hokimiyat.feature.calendar.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneId
import javax.inject.Inject
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.HolidayRepository
import uz.hokimiyat.core.data.repository.TaskRepository
import uz.hokimiyat.core.data.repository.WorkConfigRepository
import uz.hokimiyat.core.database.entity.HolidayEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees
import uz.hokimiyat.core.database.entity.WorkConfigEntity
import uz.hokimiyat.feature.calendar.domain.BusinessCalendar
import uz.hokimiyat.feature.calendar.domain.Holiday
import uz.hokimiyat.feature.calendar.domain.WorkConfig
import uz.hokimiyat.feature.tasks.domain.TaskPriority
import uz.hokimiyat.feature.tasks.domain.TaskStatus

@HiltViewModel
class CalendarViewModel @Inject constructor(
    private val taskRepository: TaskRepository,
    private val holidayRepository: HolidayRepository,
    private val authRepository: AuthRepository,
    workConfigRepository: WorkConfigRepository,
    private val businessCalendar: BusinessCalendar,
) : ViewModel() {

    private val monthAnchor = MutableStateFlow(YearMonth.now())
    private val selectedDate = MutableStateFlow<LocalDate?>(null)
    private val cachedTasks = MutableStateFlow<List<TaskWithAssignees>?>(null)
    private val errorState = MutableStateFlow<AppError?>(null)

    // Resolved once on init from the cached session user. `null` is a valid
    // value — super-admins without a department fall back to the global set.
    private val departmentId = MutableStateFlow<String?>(null)

    // Cache-then-network: NetworkBoundResource emits the cached row first
    // (or null on first cold start) and re-emits once the fetch lands. A
    // failure leaves the cached/Default value in place rather than blanking
    // the calendar — the soft error banner already covers the holiday flow.
    private val workConfigFlow: Flow<WorkConfig> = workConfigRepository.observe()
        .map { result ->
            when (result) {
                is Result.Success -> result.data?.toDomain() ?: WorkConfig.Default
                is Result.Failure -> WorkConfig.Default
            }
        }

    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
    private val holidaysFlow: Flow<List<Holiday>> = departmentId
        .flatMapLatest { deptId ->
            holidayRepository.observeForDepartment(deptId).onEach { result ->
                if (result is Result.Failure) errorState.value = result.error
            }
        }
        .map { result ->
            when (result) {
                is Result.Success -> result.data.map(HolidayEntity::toDomain)
                is Result.Failure -> emptyList()
            }
        }

    init {
        // Same hot-subscription pattern as TaskListViewModel — Room emits the
        // cached snapshot first, network refresh writes through and re-emits.
        // Failures populate the soft banner without blanking the grid.
        taskRepository.observeAllWithAssignees()
            .onEach { result ->
                when (result) {
                    is Result.Success -> {
                        cachedTasks.value = result.data
                        errorState.value = null
                    }
                    is Result.Failure -> errorState.value = result.error
                }
            }
            .launchIn(viewModelScope)

        viewModelScope.launch {
            departmentId.value = authRepository.currentUser()?.departmentId
        }
    }

    val state: StateFlow<CalendarUiState> = combine(
        monthAnchor,
        selectedDate,
        cachedTasks,
        workConfigFlow,
        combine(holidaysFlow, errorState) { holidays, err -> holidays to err },
    ) { anchor, selected, tasks, config, holidaysAndError ->
        val (holidays, error) = holidaysAndError
        val zone = runCatching { ZoneId.of(config.timezone) }
            .getOrDefault(ZoneId.systemDefault())
        val holidayIndex = businessCalendar.indexHolidays(holidays)
        CalendarUiState(
            monthAnchor = anchor,
            selectedDate = selected,
            workConfig = config,
            holidayIndex = holidayIndex,
            tasksByDay = bucketTasks(tasks.orEmpty(), zone),
            zone = zone,
            isLoading = tasks == null && error == null,
            error = error,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MS),
        initialValue = CalendarUiState(),
    )

    fun onPrevMonth() {
        monthAnchor.update { it.minusMonths(1) }
        selectedDate.value = null
    }

    fun onNextMonth() {
        monthAnchor.update { it.plusMonths(1) }
        selectedDate.value = null
    }

    fun onSelectDay(date: LocalDate) {
        selectedDate.value = date
    }

    fun onDismissSheet() {
        selectedDate.value = null
    }

    private fun bucketTasks(
        rows: List<TaskWithAssignees>,
        zone: ZoneId,
    ): Map<LocalDate, List<CalendarTaskRow>> {
        if (rows.isEmpty()) return emptyMap()
        val out = HashMap<LocalDate, MutableList<CalendarTaskRow>>()
        for (row in rows) {
            val deadline = row.task.deadline ?: continue
            val date = deadline.atZone(zone).toLocalDate()
            out.getOrPut(date) { mutableListOf() }.add(
                CalendarTaskRow(
                    id = row.task.id,
                    title = row.task.title,
                    status = TaskStatus.fromWire(row.task.status) ?: TaskStatus.Created,
                    priority = TaskPriority.fromWire(row.task.priority) ?: TaskPriority.Medium,
                    deadline = deadline,
                ),
            )
        }
        return out.mapValues { (_, list) -> list.sortedBy(CalendarTaskRow::deadline) }
    }

    private fun WorkConfigEntity.toDomain(): WorkConfig = WorkConfig(
        workStartHour = workStartHour,
        workEndHour = workEndHour,
        workDays = workDays.toSet(),
        timezone = timezone,
    )

    private companion object {
        const val STOP_TIMEOUT_MS = 5_000L
    }
}

private fun HolidayEntity.toDomain(): Holiday = Holiday(
    id = id,
    date = holidayDate,
    name = name,
    isRecurring = isRecurring,
)
