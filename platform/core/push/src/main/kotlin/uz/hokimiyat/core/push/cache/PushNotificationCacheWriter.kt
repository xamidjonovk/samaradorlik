package uz.hokimiyat.core.push.cache

import java.time.Instant
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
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

        notificationDao.upsertAll(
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
    }

    private companion object {
        val json: Json = Json { ignoreUnknownKeys = true }
    }
}
