package uz.hokimiyat.core.data.repository

import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.update
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.data.cache.NetworkBoundResource
import uz.hokimiyat.core.data.mapper.toEntity
import uz.hokimiyat.core.database.dao.NotificationDao
import uz.hokimiyat.core.database.entity.NotificationEntity
import uz.hokimiyat.core.network.api.NotificationApi
import uz.hokimiyat.core.network.api.NotificationApi.Companion.DEFAULT_PAGE_SIZE
import uz.hokimiyat.core.network.api.NotificationApi.Companion.MAX_PAGE_SIZE
import uz.hokimiyat.core.network.api.NotificationListDto

@Singleton
class NotificationRepository @Inject constructor(
    private val notificationApi: NotificationApi,
    private val notificationDao: NotificationDao,
) {

    /**
     * Authoritative unread count, populated by the most recent server
     * response. Held at repository scope so the bell badge keeps showing the
     * cross-page total even when the list screen has only loaded page 1.
     * `null` until the first fetch — the badge falls back to the local Dao
     * count in that window.
     */
    private val serverUnread = MutableStateFlow<Int?>(null)

    /**
     * Cache-then-network stream of the first page. Keeps the existing UX —
     * the inbox lights up from Room while a background fetch refreshes the
     * top of the feed and updates [serverUnread] for the badge.
     *
     * Subsequent pages go through [loadPage]; results are merged into the
     * same Room table so this Flow re-emits the combined list.
     */
    fun observeForUser(userId: String): Flow<Result<List<NotificationEntity>>> =
        object : NetworkBoundResource<List<NotificationEntity>, NotificationListDto>() {
            override fun loadFromDb(): Flow<List<NotificationEntity>> =
                notificationDao.observeForUser(userId)

            override suspend fun fetchFromNetwork(): NotificationListDto =
                notificationApi.list(page = 1, pageSize = DEFAULT_PAGE_SIZE)

            override suspend fun saveNetworkResult(api: NotificationListDto) {
                notificationDao.upsertAll(api.items.map { it.toEntity() })
                serverUnread.value = api.unread
            }
        }.asFlow()

    /**
     * Combined badge count: prefer the server total when known, fall back to
     * the local Dao count before the first fetch lands. Both sources are hot
     * — the bell stays current as Room invalidates and as later list/page
     * fetches refresh the server total.
     */
    fun observeUnreadCount(userId: String): Flow<Int> =
        combine(notificationDao.observeUnreadCount(userId), serverUnread) { local, server ->
            server ?: local
        }

    /**
     * Single-shot load of one page. Persists items into Room so the cached
     * list view picks them up via [observeForUser], and refreshes the badge
     * total from the response.
     *
     * [pageSize] is clamped to the server's hard cap — sending a larger value
     * is silently truncated and a divergent local cap would mask that.
     */
    suspend fun loadPage(
        page: Int,
        pageSize: Int = DEFAULT_PAGE_SIZE,
        unreadOnly: Boolean = false,
    ): Result<NotificationPage> = resultOf {
        val response = notificationApi.list(
            page = page.coerceAtLeast(1),
            pageSize = pageSize.coerceIn(1, MAX_PAGE_SIZE),
            unreadOnly = unreadOnly,
        )
        val entities = response.items.map { it.toEntity() }
        notificationDao.upsertAll(entities)
        serverUnread.value = response.unread
        NotificationPage(
            items = entities,
            total = response.total,
            unread = response.unread,
            page = response.page,
            pageSize = response.pageSize,
        )
    }

    suspend fun markRead(id: String): Result<Unit> = resultOf {
        notificationApi.markRead(id)
        notificationDao.markRead(id, Instant.now())
        serverUnread.update { it?.let { v -> (v - 1).coerceAtLeast(0) } }
    }

    suspend fun markAllRead(userId: String): Result<Unit> = resultOf {
        notificationApi.markAllRead()
        notificationDao.markAllRead(userId, Instant.now())
        serverUnread.value = 0
    }
}

/**
 * Page slice surfaced to feature screens. [items] is already persisted in
 * Room; the screen typically renders from [NotificationRepository.observeForUser]
 * and uses [total] / [page] only to drive the load-more affordance.
 */
data class NotificationPage(
    val items: List<NotificationEntity>,
    val total: Int,
    val unread: Int,
    val page: Int,
    val pageSize: Int,
)
