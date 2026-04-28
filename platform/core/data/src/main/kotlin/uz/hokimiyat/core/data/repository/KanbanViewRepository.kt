package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.KanbanViewApi
import uz.hokimiyat.core.network.api.KanbanViewDto

/**
 * Network-only for now. Saved views are small (a handful per user), so the
 * round-trip cost is acceptable until feature:kanban needs offline editing —
 * at which point this grows a Room entity + NetworkBoundResource flow.
 */
@Singleton
class KanbanViewRepository @Inject constructor(
    private val kanbanViewApi: KanbanViewApi,
) {

    suspend fun list(): Result<List<KanbanViewDto>> = resultOf { kanbanViewApi.list() }

    suspend fun create(view: KanbanViewDto): Result<KanbanViewDto> = resultOf {
        kanbanViewApi.create(view)
    }

    suspend fun delete(id: String): Result<Unit> = resultOf { kanbanViewApi.delete(id) }
}
