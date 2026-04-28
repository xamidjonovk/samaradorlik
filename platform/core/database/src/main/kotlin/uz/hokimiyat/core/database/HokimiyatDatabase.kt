package uz.hokimiyat.core.database

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.TypeConverters
import uz.hokimiyat.core.database.converters.Converters
import uz.hokimiyat.core.database.dao.DepartmentDao
import uz.hokimiyat.core.database.dao.HolidayDao
import uz.hokimiyat.core.database.dao.NotificationDao
import uz.hokimiyat.core.database.dao.TaskDao
import uz.hokimiyat.core.database.dao.WorkConfigDao
import uz.hokimiyat.core.database.entity.DepartmentEntity
import uz.hokimiyat.core.database.entity.HolidayEntity
import uz.hokimiyat.core.database.entity.NotificationEntity
import uz.hokimiyat.core.database.entity.TaskAssigneeEntity
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.WorkConfigEntity

/**
 * Local cache backing the offline-first persistence layer wired in
 * projects-yjc.12. Schema baseline at v1; future migrations land in
 * core/database/migrations/.
 *
 * exportSchema = true so room-schemas/ acts as a paper trail when columns
 * change — a missing schema diff in PR review is the cheap signal that
 * a migration was forgotten.
 */
@Database(
    entities = [
        TaskEntity::class,
        TaskAssigneeEntity::class,
        DepartmentEntity::class,
        WorkConfigEntity::class,
        NotificationEntity::class,
        HolidayEntity::class,
    ],
    version = HokimiyatDatabase.VERSION,
    exportSchema = true,
)
@TypeConverters(Converters::class)
abstract class HokimiyatDatabase : RoomDatabase() {

    abstract fun taskDao(): TaskDao
    abstract fun departmentDao(): DepartmentDao
    abstract fun workConfigDao(): WorkConfigDao
    abstract fun notificationDao(): NotificationDao
    abstract fun holidayDao(): HolidayDao

    companion object {
        const val VERSION = 1
        const val FILE_NAME = "hokimiyat.db"
    }
}
