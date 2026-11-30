package uz.hokimiyat.platform.navigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.data.repository.ProfileRepository
import uz.hokimiyat.core.network.api.PerformanceDto

/**
 * Read-only performance view backing the profile "Samaradorlik" tab: personal
 * KPIs, department standing, score-history timeline and derived milestone
 * badges. Mirrors the web PerformanceTab; nothing here is editable.
 */
data class PerformanceUiState(
    val loading: Boolean = true,
    val data: PerformanceDto? = null,
    val error: String? = null,
)

@HiltViewModel
class PerformanceViewModel @Inject constructor(
    private val profileRepository: ProfileRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(PerformanceUiState())
    val state: StateFlow<PerformanceUiState> = _state.asStateFlow()

    init {
        load()
    }

    fun load() {
        _state.update { it.copy(loading = true, error = null) }
        viewModelScope.launch {
            when (val r = profileRepository.performance()) {
                is Result.Success ->
                    _state.update { it.copy(loading = false, data = r.data) }
                is Result.Failure ->
                    _state.update {
                        it.copy(loading = false, error = r.error.message ?: "Maʼlumot yuklanmadi")
                    }
            }
        }
    }
}
