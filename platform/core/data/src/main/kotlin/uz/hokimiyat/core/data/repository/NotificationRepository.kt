package uz.hokimiyat.core.data.repository

import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.data.cache.NetworkBoundResource
import uz.hokimiyat.core.data.mapper.toEntity
import uz.hokimiyat.core.database.dao.NotificationDao
import uz.hokimiyat.core.database.entity.NotificationEntity
import uz.hokimiyat.core.network.api.NotificationApi

@Singleton
class NotificationRepository @Inject constructor(
    private val notificationApi: NotificationApi,
    private val notificationDao: NotificationDao,
) {

    fun observeForUser(userId: String): Flow<Result<List<NotificationEntity>>> =
        object : NetworkBoundResource<List<NotificationEntity>, List<NotificationEntity>>() {
            override fun loadFromDb(): Flow<List<NotificationEntity>> =
                notificationDao.observeForUser(userId)

            override suspend fun fetchFromNetwork(): List<NotificationEntity> =
                notificationApi.list().map { it.toEntity() }

            override suspend fun saveNetworkResult(api: List<NotificationEntity>) {
                notificationDao.upsertAll(api)
            }
        }.asFlow()

    fun observeUnreadCount(userId: String): Flow<Int> = notificationDao.observeUnreadCount(userId)

    suspend fun markRead(id: String): Result<Unit> = resultOf {
        notificationApi.markRead(id)
        notificationDao.markRead(id, Instant.now())
    }

    suspend fun markAllRead(userId: String): Result<Unit> = resultOf {
        notificationApi.markAllRead()
        notificationDao.markAllRead(userId, Instant.now())
    }
}
