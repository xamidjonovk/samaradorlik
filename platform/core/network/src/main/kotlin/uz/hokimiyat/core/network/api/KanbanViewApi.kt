package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path

/**
 * Saved Kanban board configurations (column order, filter chips). Mirrors the
 * `saved_views` resource on the backend that mobile/src/lib/kanbanFilters.ts
 * persists.
 */
interface KanbanViewApi {

    @GET("kanban-views")
    suspend fun list(): List<KanbanViewDto>

    @POST("kanban-views")
    suspend fun create(@Body body: KanbanViewDto): KanbanViewDto

    @DELETE("kanban-views/{id}")
    suspend fun delete(@Path("id") id: String)
}

@Serializable
data class KanbanViewDto(
    val id: String? = null,
    val name: String,
    @SerialName("owner_id") val ownerId: String,
    /** Status keys ordered as columns. */
    val columns: List<String> = emptyList(),
    /** Free-form JSON filter payload — same shape feature:kanban consumes. */
    val filters: kotlinx.serialization.json.JsonElement? = null,
    @SerialName("is_default") val isDefault: Boolean = false,
)
