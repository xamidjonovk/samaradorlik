package uz.hokimiyat.core.database.entity

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import java.time.LocalDate

/**
 * Local cache of resolved holidays. `departmentId` records the scope the row
 * was fetched under (null = global) — repository writes overwrite a single
 * scope at a time so the merged set rendered by the UI matches what the
 * backend last served for that user's department.
 */
@Entity(
    tableName = "holidays",
    indices = [Index("department_id"), Index("holiday_date")],
)
data class HolidayEntity(
    @PrimaryKey val id: String,
    @ColumnInfo(name = "holiday_date") val holidayDate: LocalDate,
    val name: String,
    @ColumnInfo(name = "is_recurring") val isRecurring: Boolean,
    @ColumnInfo(name = "department_id") val departmentId: String?,
)
