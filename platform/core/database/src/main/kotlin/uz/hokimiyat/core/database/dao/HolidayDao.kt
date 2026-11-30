package uz.hokimiyat.core.database.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow
import uz.hokimiyat.core.database.entity.HolidayEntity

@Dao
interface HolidayDao {

    /**
     * `department_id IS :deptId` matches both null↔null (global) and
     * exact uuid — Room binds null params correctly with IS comparison
     * where `=` would always evaluate false.
     */
    @Query("SELECT * FROM holidays WHERE department_id IS :deptId ORDER BY holiday_date ASC")
    fun observeForDepartment(deptId: String?): Flow<List<HolidayEntity>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(holidays: List<HolidayEntity>)

    @Query("DELETE FROM holidays WHERE department_id IS :deptId")
    suspend fun clearForDepartment(deptId: String?)

    /**
     * Atomic clear-and-replace for one department scope. Avoids an
     * intermediate empty-list emission to UI observers between the two
     * statements.
     */
    @Transaction
    suspend fun replaceForDepartment(deptId: String?, holidays: List<HolidayEntity>) {
        clearForDepartment(deptId)
        if (holidays.isNotEmpty()) upsertAll(holidays)
    }

    @Query("DELETE FROM holidays")
    suspend fun clear()
}
