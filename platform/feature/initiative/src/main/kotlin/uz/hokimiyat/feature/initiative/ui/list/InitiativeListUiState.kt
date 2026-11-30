package uz.hokimiyat.feature.initiative.ui.list

import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.feature.initiative.domain.InitiativeStatus

/**
 * Screen state for [InitiativeListScreen].
 * [items] holds the current page; [total] comes from the paginated envelope.
 * [error] is a soft banner so a failed refresh still shows the cached list.
 */
data class InitiativeListUiState(
    val items: List<InitiativeListItem> = emptyList(),
    val total: Int = 0,
    /** Active status filter; null = show all. */
    val statusFilter: InitiativeStatus? = null,
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val error: AppError? = null,
    /** Current page (1-based) driving the next load-more call. */
    val page: Int = 1,
    /** True when there are more pages to fetch. */
    val hasMore: Boolean = false,
)

/** Flat row projection for a single list item. */
data class InitiativeListItem(
    val id: String,
    val title: String,
    val bodyPreview: String?,
    val status: InitiativeStatus,
    val creatorName: String?,
    val fileCount: Int,
    val createdAt: String,
)

/** Status chips shown in the filter bar. Excludes `new` — it's a transient dept-head view. */
internal val STATUS_FILTER_CHIPS: List<InitiativeStatus> = listOf(
    InitiativeStatus.Draft,
    InitiativeStatus.New,
    InitiativeStatus.Approved,
    InitiativeStatus.Rejected,
)
