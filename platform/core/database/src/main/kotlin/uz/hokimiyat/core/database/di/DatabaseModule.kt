package uz.hokimiyat.core.database.di

import android.content.Context
import androidx.room.Room
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import uz.hokimiyat.core.database.HokimiyatDatabase
import uz.hokimiyat.core.database.dao.DepartmentDao
import uz.hokimiyat.core.database.dao.HolidayDao
import uz.hokimiyat.core.database.dao.NotificationDao
import uz.hokimiyat.core.database.dao.TaskDao
import uz.hokimiyat.core.database.dao.WorkConfigDao
import uz.hokimiyat.core.database.migrations.ALL_MIGRATIONS

@Module
@InstallIn(SingletonComponent::class)
object DatabaseModule {

    @Provides
    @Singleton
    fun provideDatabase(@ApplicationContext context: Context): HokimiyatDatabase =
        Room.databaseBuilder(context, HokimiyatDatabase::class.java, HokimiyatDatabase.FILE_NAME)
            // No fallback to destructive migration — migrations land per-version
            // under core/database/migrations/ and are exercised by the schema
            // diffs in room-schemas/.
            .addMigrations(*ALL_MIGRATIONS)
            .build()

    @Provides
    fun provideTaskDao(db: HokimiyatDatabase): TaskDao = db.taskDao()

    @Provides
    fun provideDepartmentDao(db: HokimiyatDatabase): DepartmentDao = db.departmentDao()

    @Provides
    fun provideWorkConfigDao(db: HokimiyatDatabase): WorkConfigDao = db.workConfigDao()

    @Provides
    fun provideNotificationDao(db: HokimiyatDatabase): NotificationDao = db.notificationDao()

    @Provides
    fun provideHolidayDao(db: HokimiyatDatabase): HolidayDao = db.holidayDao()
}
