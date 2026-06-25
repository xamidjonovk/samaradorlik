package uz.hokimiyat.core.database.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.database.entity.DepartmentEntity

@Dao
interface DepartmentDao {

    @Query("SELECT * FROM departments ORDER BY name COLLATE NOCASE ASC")
    fun observeAll(): Flow<List<DepartmentEntity>>

    @Query("SELECT * FROM departments WHERE id = :id")
    fun observeById(id: String): Flow<DepartmentEntity?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(departments: List<DepartmentEntity>)

    @Query("DELETE FROM departments")
    suspend fun clear()
}
