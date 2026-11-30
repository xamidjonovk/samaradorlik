package uz.hokimiyat.feature.initiative.ui.list

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.InitiativeRepository
import uz.hokimiyat.core.network.api.InitiativeApi
import uz.hokimiyat.feature.initiative.domain.InitiativeStatus

@HiltViewModel
class InitiativeListViewModel @Inject constructor(
    private val repository: InitiativeRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(InitiativeListUiState())
    val state: StateFlow<InitiativeListUiState> = _state.asStateFlow()

    init {
        load(reset = true)
    }

    fun onStatusFilter(status: InitiativeStatus?) {
        _state.update { it.copy(statusFilter = status, page = 1) }
        load(reset = true)
    }

    fun refresh() {
        if (_state.value.isRefreshing) return
        _state.update { it.copy(isRefreshing = true) }
        load(reset = true)
    }

    /** Load the next page when the list scrolls near the end. */
    fun loadMore() {
        val current = _state.value
        if (current.isLoading || !current.hasMore) return
        load(reset = false)
    }

    private fun load(reset: Boolean) {
        val current = _state.value
        val page = if (reset) 1 else current.page
        _state.update {
            if (reset) it.copy(isLoading = true, error = null)
            else it.copy(isLoading = true)
        }
        viewModelScope.launch {
            repository.list(
                page = page,
                pageSize = InitiativeApi.DEFAULT_PAGE_SIZE,
                scope = "mine",
                status = current.statusFilter?.wire,
            )
                .onSuccess { dto ->
                    val newItems = dto.items.map { raw ->
                        InitiativeListItem(
                            id = raw.id,
                            title = raw.title,
                            bodyPreview = raw.body?.take(120),
                            status = InitiativeStatus.fromWire(raw.status)
                                ?: InitiativeStatus.Draft,
                            creatorName = raw.creator?.fullName,
                            fileCount = raw.fileCount,
                            createdAt = raw.createdAt,
                        )
                    }
                    _state.update { s ->
                        val combined = if (reset) newItems else s.items + newItems
                        s.copy(
                            items = combined,
                            total = dto.total,
                            page = page + 1,
                            hasMore = combined.size < dto.total,
                            isLoading = false,
                            isRefreshing = false,
                            error = null,
                        )
                    }
                }
                .onFailure { err ->
                    _state.update {
                        it.copy(isLoading = false, isRefreshing = false, error = err)
                    }
                }
        }
    }
}
