package uz.hokimiyat.platform.navigation

import kotlinx.serialization.Serializable

sealed interface Route {
    @Serializable data object Login : Route
    @Serializable data class Setup2fa(val bootstrapToken: String, val expiresInSeconds: Long) : Route
    @Serializable data class ChangePassword(
        val passwordChangeToken: String,
        val expiresInSeconds: Long,
    ) : Route
    @Serializable data object Tasks : Route
    @Serializable data object Dashboard : Route
    @Serializable data class TaskDetail(val id: String) : Route
    @Serializable data class TaskNew(val parentTaskId: String? = null) : Route
    @Serializable data object Kanban : Route
    @Serializable data object Calendar : Route
    @Serializable data object Reports : Route
    @Serializable data object Notifications : Route
    @Serializable data object VirtualOffice : Route
    @Serializable data object Initiative : Route
    @Serializable data class InitiativeDetail(val id: String) : Route
    @Serializable data object InitiativeCreate : Route
    @Serializable data object More : Route
    @Serializable data object Settings : Route
    @Serializable data object EditProfile : Route
    @Serializable data object LinkTelegram : Route
}
