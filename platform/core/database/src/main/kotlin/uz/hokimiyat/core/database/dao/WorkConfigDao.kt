package uz.hokimiyat.core.database.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.database.entity.WorkConfigEntity

@Dao
interface WorkConfigDao {

    @Query("SELECT * FROM work_config WHERE id = :id LIMIT 1")
    fun observe(id: Int = WorkConfigEntity.SINGLETON_ID): Flow<WorkConfigEntity?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(config: WorkConfigEntity)

    @Query("DELETE FROM work_config")
    suspend fun clear()
}
