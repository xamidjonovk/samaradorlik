package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Pagination defaults mirror the backend (`page=1`, `page_size=20`,
 * `unread_only=false`). The server clamps page_size to 100 — passing a
 * larger value is silently capped, so callers should respect [MAX_PAGE_SIZE]
 * when they care about the requested size matching the response.
 */
interface NotificationApi {

    @GET("notifications")
    suspend fun list(
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = DEFAULT_PAGE_SIZE,
        @Query("unread_only") unreadOnly: Boolean = false,
    ): NotificationListDto

    @POST("notifications/{id}/read")
    suspend fun markRead(@Path("id") id: String)

    @POST("notifications/read-all")
    suspend fun markAllRead()

    companion object {
        const val DEFAULT_PAGE_SIZE: Int = 20
        const val MAX_PAGE_SIZE: Int = 100
    }
}

@Serializable
data class NotificationListDto(
    val items: List<NotificationDto>,
    val total: Int,
    /** Server-computed unread count across all pages — the badge source of truth. */
    val unread: Int,
    val page: Int,
    @SerialName("page_size") val pageSize: Int,
)

@Serializable
data class NotificationDto(
    val id: String,
    @SerialName("user_id") val userId: String,
    val type: String,
    val title: String,
    val body: String,
    /** Backend's `Record<string, unknown>` — kept as raw JSON, decoded on demand. */
    val data: kotlinx.serialization.json.JsonElement? = null,
    @SerialName("is_read") val isRead: Boolean = false,
    @SerialName("read_at") val readAt: String? = null,
    @SerialName("created_at") val createdAt: String,
)
