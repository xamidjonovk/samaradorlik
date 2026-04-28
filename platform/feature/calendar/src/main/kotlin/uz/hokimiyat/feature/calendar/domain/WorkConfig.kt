package uz.hokimiyat.feature.calendar.domain

/**
 * Org-wide working schedule. Mirrors the backend `WorkConfig` shape and the
 * Room [uz.hokimiyat.core.database.entity.WorkConfigEntity] row — kept in
 * domain (not Room) so calendar logic can be unit-tested without Android
 * dependencies. Repository layer maps the entity to this type.
 *
 * `workDays` uses the backend convention: `0 = Mon … 6 = Sun`.
 */
data class WorkConfig(
    val workStartHour: Int,
    val workEndHour: Int,
    val workDays: Set<Int>,
    val timezone: String,
) {
    companion object {
        /** Mirrors `DEFAULT_WORK_CONFIG` in mobile/src/lib/businessCalendar.ts. */
        val Default: WorkConfig = WorkConfig(
            workStartHour = 9,
            workEndHour = 18,
            workDays = setOf(0, 1, 2, 3, 4),
            timezone = "Asia/Tashkent",
        )
    }
}
