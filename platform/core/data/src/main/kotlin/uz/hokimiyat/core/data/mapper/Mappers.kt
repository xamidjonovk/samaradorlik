package uz.hokimiyat.core.data.mapper

import java.time.Instant
import java.time.LocalDate
import java.time.format.DateTimeParseException
import uz.hokimiyat.core.database.entity.DepartmentEntity
import uz.hokimiyat.core.database.entity.HolidayEntity
import uz.hokimiyat.core.database.entity.NotificationEntity
import uz.hokimiyat.core.database.entity.TaskAssigneeEntity
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.WorkConfigEntity
import uz.hokimiyat.core.network.api.DepartmentDto
import uz.hokimiyat.core.network.api.HolidayDto
import uz.hokimiyat.core.network.api.NotificationDto
import uz.hokimiyat.core.network.api.TaskAssigneeDto
import uz.hokimiyat.core.network.api.TaskDto
import uz.hokimiyat.core.network.api.WorkConfigDto

/**
 * DTO ↔ Entity converters. Lives in core:data so the wire layer stays free of
 * Room types and the database stays free of Retrofit DTOs — both depend only
 * on this module's mapping surface.
 */

internal fun TaskDto.toEntity(now: Instant): TaskEntity = TaskEntity(
    id = id,
    title = title,
    description = description,
    type = type,
    priority = priority,
    status = status,
    creatorId = creatorId,
    departmentId = departmentId,
    deadline = deadline?.toInstantOrNull(),
    tags = tags,
    totalPausedMinutes = totalPausedMinutes,
    overdueReason = overdueReason,
    completedAt = completedAt?.toInstantOrNull(),
    cancelledAt = cancelledAt?.toInstantOrNull(),
    cancellationReason = cancellationReason,
    createdAt = createdAt.toInstantOrEpoch(),
    updatedAt = updatedAt.toInstantOrEpoch(),
    activeBlockerCount = activeBlockerCount,
    activeFlags = activeFlags,
    parentTaskId = parentTaskId,
    commentCount = commentCount,
    lastCommentAt = lastCommentAt?.toInstantOrNull(),
    cachedAt = now,
)

internal fun TaskAssigneeDto.toEntity(taskId: String): TaskAssigneeEntity = TaskAssigneeEntity(
    taskId = taskId,
    userId = userId,
    fullName = fullName,
    email = email,
    isResponsible = isResponsible,
    status = status,
    completedAt = completedAt?.toInstantOrNull(),
    notificationOutcome = notificationOutcome,
    notificationAt = notificationAt?.toInstantOrNull(),
    notificationSkipReason = notificationSkipReason,
)

internal fun NotificationDto.toEntity(): NotificationEntity = NotificationEntity(
    id = id,
    userId = userId,
    type = type,
    title = title,
    body = body,
    dataJson = data?.toString(),
    isRead = isRead,
    readAt = readAt?.toInstantOrNull(),
    createdAt = createdAt.toInstantOrEpoch(),
)

internal fun DepartmentDto.toEntity(): DepartmentEntity = DepartmentEntity(
    id = id,
    name = name,
    code = code,
    parentId = parentId,
    headId = headId,
)

/**
 * Recurring holidays ride on an arbitrary anchor year — the consuming
 * domain code matches them by [java.time.MonthDay], so the year column
 * is informational. Unparseable dates fall back to epoch start so a single
 * malformed payload row doesn't drop the rest of the list.
 */
internal fun HolidayDto.toEntity(deptId: String?): HolidayEntity = HolidayEntity(
    id = id,
    holidayDate = holidayDate.toLocalDateOrEpoch(),
    name = name,
    isRecurring = isRecurring,
    departmentId = deptId,
)

internal fun WorkConfigDto.toEntity(): WorkConfigEntity = WorkConfigEntity(
    workStartHour = workStartHour,
    workEndHour = workEndHour,
    workDays = workDays,
    timezone = timezone,
    updatedAt = updatedAt?.toInstantOrNull(),
)

private fun String.toInstantOrNull(): Instant? = try {
    Instant.parse(this)
} catch (_: DateTimeParseException) {
    null
}

private fun String.toInstantOrEpoch(): Instant = toInstantOrNull() ?: Instant.EPOCH

private fun String.toLocalDateOrEpoch(): LocalDate = try {
    LocalDate.parse(this)
} catch (_: DateTimeParseException) {
    LocalDate.EPOCH
}
