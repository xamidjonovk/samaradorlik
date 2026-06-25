package uz.hokimiyat.core.database.entity

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

@Entity(
    tableName = "departments",
    indices = [Index("parent_id")],
)
data class DepartmentEntity(
    @PrimaryKey val id: String,
    val name: String,
    val code: String?,
    @ColumnInfo(name = "parent_id") val parentId: String?,
    @ColumnInfo(name = "head_id") val headId: String?,
)
