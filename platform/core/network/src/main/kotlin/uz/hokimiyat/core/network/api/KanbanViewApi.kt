package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Per-user saved board configurations. Mirrors the `/saved-views` resource
 * served by `backend/app/domains/saved_views/api.py` and consumed on web
 * by `mobile/src/lib/api.ts:savedViewsApi`. The `config` payload is
 * intentionally schema-less at the wire — feature:kanban serializes its
 * `KanbanViewConfig` in/out via a local codec so other scopes (reports,
 * tasks…) can reuse the same endpoint with a different shape later.
 */
interface KanbanViewApi {

    @GET("saved-views")
    suspend fun list(@Query("scope") scope: String? = null): List<SavedViewDto>

    @POST("saved-views")
    suspend fun create(@Body body: SavedViewCreateBody): SavedViewDto

    @PATCH("saved-views/{id}")
    suspend fun update(@Path("id") id: String, @Body body: SavedViewUpdateBody): SavedViewDto

    @DELETE("saved-views/{id}")
    suspend fun delete(@Path("id") id: String)
}

@Serializable
data class SavedViewDto(
    val id: String,
    @SerialName("user_id") val userId: String,
    val scope: String,
    val name: String,
    val config: JsonElement,
    @SerialName("created_at") val createdAt: String,
    @SerialName("updated_at") val updatedAt: String,
)

@Serializable
data class SavedViewCreateBody(
    val name: String,
    val scope: String,
    val config: JsonElement,
)

@Serializable
data class SavedViewUpdateBody(
    val name: String? = null,
    val config: JsonElement? = null,
)
