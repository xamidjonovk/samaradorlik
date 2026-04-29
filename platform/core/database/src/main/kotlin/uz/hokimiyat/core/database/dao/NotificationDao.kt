package uz.hokimiyat.core.database.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import java.time.Instant
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.database.entity.NotificationEntity

@Dao
interface NotificationDao {

    @Query("SELECT * FROM notifications WHERE user_id = :userId ORDER BY created_at DESC")
    fun observeForUser(userId: String): Flow<List<NotificationEntity>>

    @Query("SELECT COUNT(*) FROM notifications WHERE user_id = :userId AND is_read = 0")
    fun observeUnreadCount(userId: String): Flow<Int>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(notifications: List<NotificationEntity>)

    /**
     * Insert without overwriting. Returned row ids are positive for inserts and
     * `-1` for ignored rows — push writer uses this to bump the badge only for
     * genuinely new messages and skip duplicate FCM deliveries.
     */
    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertIfAbsent(notifications: List<NotificationEntity>): List<Long>

    @Query("UPDATE notifications SET is_read = 1, read_at = :readAt WHERE id = :id AND is_read = 0")
    suspend fun markRead(id: String, readAt: Instant): Int

    @Query("UPDATE notifications SET is_read = 1, read_at = :readAt WHERE user_id = :userId AND is_read = 0")
    suspend fun markAllRead(userId: String, readAt: Instant)

    @Query("DELETE FROM notifications WHERE user_id = :userId")
    suspend fun clearForUser(userId: String)
}
