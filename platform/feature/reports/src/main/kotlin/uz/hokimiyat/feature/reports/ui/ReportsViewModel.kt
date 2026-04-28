package uz.hokimiyat.feature.reports.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import java.time.LocalDate
import javax.inject.Inject
import kotlinx.coroutines.Job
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
import uz.hokimiyat.core.data.repository.DepartmentRepository
import uz.hokimiyat.core.data.repository.ReportRepository
import uz.hokimiyat.core.network.api.KpiPayloadDto
import uz.hokimiyat.core.network.api.KpiRowDto

/**
 * Mirrors `mobile/app/reports.tsx` behavior: load KPI for the current
 * [ReportRange] + dept, recompute totals + top-10 client-side, and stream
 * an xlsx export to cacheDir on demand.
 *
 * Role gating happens once on init from the cached AuthUser. Department
 * scoping (the chip strip) only renders for `super_admin`/`rahbar` per the
 * web/mobile contract; everyone else gets their own department implicitly
 * server-side.
 */
@HiltViewModel
class ReportsViewModel @Inject constructor(
    private val reportRepository: ReportRepository,
    private val departmentRepository: DepartmentRepository,
    authRepository: AuthRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(ReportsUiState())
    val state: StateFlow<ReportsUiState> = _state.asStateFlow()

    private var loadJob: Job? = null

    init {
        viewModelScope.launch {
            val user = authRepository.currentUser()
            val role = user?.role
            val canView = role in ALLOWED_ROLES
            val canScopeDept = role in DEPT_SCOPED_ROLES
            _state.update {
                it.copy(
                    canView = canView,
                    canScopeDept = canScopeDept,
                    isLoading = canView,
                )
            }
            if (!canView) return@launch
            if (canScopeDept) observeDepartments()
            load()
        }
    }

    fun setRange(from: LocalDate, to: LocalDate) {
        if (_state.value.range.from == from && _state.value.range.to == to) return
        _state.update { it.copy(range = ReportRange(from, to)) }
        load()
    }

    fun applyPreset(days: Long) {
        val end = LocalDate.now()
        setRange(end.minusDays(days), end)
    }

    fun setDepartmentId(id: String?) {
        if (_state.value.departmentId == id) return
        _state.update { it.copy(departmentId = id) }
        load()
    }

    fun retry() {
        load()
    }

    fun exportXlsx() {
        if (_state.value.isExporting) return
        val range = _state.value.range
        val deptId = _state.value.departmentId
        _state.update { it.copy(isExporting = true) }
        viewModelScope.launch {
            reportRepository
                .downloadXlsx(
                    from = "${range.from}T00:00:00",
                    to = "${range.to}T23:59:59",
                    departmentId = deptId,
                )
                .onSuccess { file ->
                    _state.update {
                        it.copy(
                            isExporting = false,
                            exportEvent = ExportEvent(filePath = file.absolutePath),
                        )
                    }
                }
                .onFailure { err ->
                    _state.update { it.copy(isExporting = false, error = err) }
                }
        }
    }

    fun consumeExportEvent() {
        _state.update { it.copy(exportEvent = null) }
    }

    private fun observeDepartments() {
        departmentRepository.observeAll()
            .onEach { result ->
                if (result is Result.Success) {
                    val chips = result.data
                        .map { DepartmentChip(id = it.id, name = it.name) }
                        .sortedBy { it.name }
                    _state.update { it.copy(departments = chips) }
                }
            }
            .launchIn(viewModelScope)
    }

    private fun load() {
        loadJob?.cancel()
        loadJob = viewModelScope.launch {
            val range = _state.value.range
            val deptId = _state.value.departmentId
            _state.update { it.copy(isLoading = true, error = null) }
            reportRepository
                .kpi(
                    from = "${range.from}T00:00:00",
                    to = "${range.to}T23:59:59",
                    departmentId = deptId,
                )
                .onSuccess { payload -> _state.update { it.applyPayload(payload) } }
                .onFailure { err -> _state.update { it.copy(isLoading = false, error = err) } }
        }
    }

    private companion object {
        // Mirrors mobile's ALLOWED_ROLES/DEPT_SCOPED_ROLES — kept in sync as
        // raw wire strings since the role enum isn't ported yet on this side.
        val ALLOWED_ROLES = setOf("super_admin", "rahbar", "bolim_boshlighi", "kuzatuvchi")
        val DEPT_SCOPED_ROLES = setOf("super_admin", "rahbar")
    }
}

private fun ReportsUiState.applyPayload(payload: KpiPayloadDto): ReportsUiState {
    val current = payload.current.map { it.toUi() }
    val yoy = payload.yoy.map { it.toUi() }
    return copy(
        summary = ReportSummary.from(current = current, yoy = yoy),
        allRows = current,
        topRows = current.sortedByDescending { it.completionPct }.take(10),
        yoyByUserId = yoy.associateBy { it.userId },
        isLoading = false,
        error = null,
    )
}

private fun KpiRowDto.toUi(): KpiRow = KpiRow(
    userId = userId,
    fullName = fullName,
    email = email,
    departmentId = departmentId,
    assigned = assigned,
    done = done,
    completionPct = completionPct,
    avgDelayHours = avgDelayHours,
    blockers = blockers,
    score = score,
)

