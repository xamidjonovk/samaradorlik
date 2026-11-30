package uz.hokimiyat.core.database.converters

import androidx.room.TypeConverter
import java.time.Instant
import java.time.LocalDate
import java.time.format.DateTimeParseException
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json

/**
 * Room type converters. Backend timestamps are ISO-8601 with timezone, so
 * Instant is the natural fit — defer LocalDateTime/zoned conversion to the UI
 * layer which knows the user's locale.
 *
 * Lists are JSON-encoded rather than comma-joined so values containing commas
 * (notes, tag labels) round-trip safely.
 */
internal object Converters {

    private val json = Json { ignoreUnknownKeys = true }
    private val stringList = ListSerializer(String.serializer())
    private val intList = ListSerializer(Int.serializer())

    @TypeConverter
    @JvmStatic
    fun fromInstant(value: Instant?): String? = value?.toString()

    @TypeConverter
    @JvmStatic
    fun toInstant(value: String?): Instant? = value?.let {
        try {
            Instant.parse(it)
        } catch (_: DateTimeParseException) {
            null
        }
    }

    @TypeConverter
    @JvmStatic
    fun fromLocalDate(value: LocalDate?): String? = value?.toString()

    @TypeConverter
    @JvmStatic
    fun toLocalDate(value: String?): LocalDate? = value?.let {
        try {
            LocalDate.parse(it)
        } catch (_: DateTimeParseException) {
            null
        }
    }

    @TypeConverter
    @JvmStatic
    fun fromStringList(value: List<String>?): String? =
        value?.let { json.encodeToString(stringList, it) }

    @TypeConverter
    @JvmStatic
    fun toStringList(value: String?): List<String> =
        if (value.isNullOrBlank()) emptyList() else json.decodeFromString(stringList, value)

    @TypeConverter
    @JvmStatic
    fun fromIntList(value: List<Int>?): String? =
        value?.let { json.encodeToString(intList, it) }

    @TypeConverter
    @JvmStatic
    fun toIntList(value: String?): List<Int> =
        if (value.isNullOrBlank()) emptyList() else json.decodeFromString(intList, value)
}
