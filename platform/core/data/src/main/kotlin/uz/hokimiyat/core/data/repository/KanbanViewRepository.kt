package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.json.JsonElement
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.KanbanViewApi
import uz.hokimiyat.core.network.api.SavedViewCreateBody
import uz.hokimiyat.core.network.api.SavedViewDto
import uz.hokimiyat.core.network.api.SavedViewUpdateBody

/**
 * Network-only for now. Saved views are small (a handful per user), so the
 * round-trip cost is acceptable until feature:kanban needs offline editing —
 * at which point this grows a Room entity + NetworkBoundResource flow.
 *
 * The `scope` parameter is forwarded to the server so the same store can
 * back kanban / reports / tasks views without overlap.
 */
@Singleton
class KanbanViewRepository @Inject constructor(
    private val kanbanViewApi: KanbanViewApi,
) {

    suspend fun list(scope: String? = null): Result<List<SavedViewDto>> = resultOf {
        kanbanViewApi.list(scope)
    }

    suspend fun create(name: String, scope: String, config: JsonElement): Result<SavedViewDto> =
        resultOf {
            kanbanViewApi.create(SavedViewCreateBody(name = name, scope = scope, config = config))
        }

    suspend fun update(
        id: String,
        name: String? = null,
        config: JsonElement? = null,
    ): Result<SavedViewDto> = resultOf {
        kanbanViewApi.update(id, SavedViewUpdateBody(name = name, config = config))
    }

    suspend fun delete(id: String): Result<Unit> = resultOf { kanbanViewApi.delete(id) }
}
