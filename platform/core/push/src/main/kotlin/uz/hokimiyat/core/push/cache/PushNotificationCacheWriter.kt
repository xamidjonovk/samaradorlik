package uz.hokimiyat.core.push.cache

import java.time.Instant
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import uz.hokimiyat.core.data.repository.NotificationRepository
import uz.hokimiyat.core.database.dao.NotificationDao
import uz.hokimiyat.core.database.entity.NotificationEntity
import uz.hokimiyat.core.datastore.tokens.TokenStore

/**
 * Mirrors mobile's `qc.invalidateQueries({ queryKey: ["notifications"] })` on
 * inbound push: persist the message into the local notifications table so the
 * notifications screen reflects it immediately without waiting for a refetch.
 *
 * Returns silently when there's no logged-in user — pushes received while
 * unauthenticated (rare; usually we've already cleared the FCM token) shouldn't
 * leak rows that don't belong to anyone.
 */
@Singleton
class PushNotificationCacheWriter @Inject constructor(
    private val notificationDao: NotificationDao,
    private val notificationRepository: NotificationRepository,
    private val tokenStore: TokenStore,
) {

    suspend fun cache(
        messageId: String?,
        type: String,
        title: String,
        body: String,
        data: Map<String, String>,
    ) {
        val userId = tokenStore.userId() ?: return

        val dataJson = if (data.isEmpty()) {
            null
        } else {
            json.encodeToString(
                JsonObject.serializer(),
                JsonObject(data.mapValues { (_, v) -> JsonPrimitive(v) }),
            )
        }

        // IGNORE strategy + row-id check dedupes redelivered FCM messages
        // sharing the same id. Only bump the badge when this call actually
        // inserted a new unread row — REPLACE would have silently overwritten
        // a locally-marked-read row and double-counted on retries.
        val insertedIds = notificationDao.insertIfAbsent(
            listOf(
                NotificationEntity(
                    id = messageId ?: UUID.randomUUID().toString(),
                    userId = userId,
                    type = type,
                    title = title,
                    body = body,
                    dataJson = dataJson,
                    isRead = false,
                    readAt = null,
                    createdAt = Instant.now(),
                ),
            ),
        )
        if (insertedIds.any { it != -1L }) {
            notificationRepository.bumpUnreadFromPush()
        }
    }

    private companion object {
        val json: Json = Json { ignoreUnknownKeys = true }
    }
}
