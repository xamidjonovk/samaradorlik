package uz.hokimiyat.core.common.permission

/**
 * Backend permission keys (from /me/permissions), kept in sync with the web
 * client's `usePermissions` checks and the backend `Permission` enum
 * (app/shared/core/rbac.py).
 *
 * Mobile gates the virtual-office tab + voice/chat task creation on these so
 * access tracks the same RBAC — role grants plus per-user overrides — instead
 * of the cached login `role` string.
 */
object Permissions {
    /** Open the virtual office + dept structure (read-only). */
    const val VIRTUAL_OFFICE_VIEW = "virtual_office:view"

    /** Create tasks via the voice/chat agent. */
    const val VIRTUAL_OFFICE_MANAGE = "virtual_office:manage"
}

/** True when the caller may open the virtual office. */
fun Set<String>.canViewVirtualOffice(): Boolean =
    contains(Permissions.VIRTUAL_OFFICE_VIEW)

/** True when the caller may create tasks via voice/chat in the virtual office. */
fun Set<String>.canManageVirtualOffice(): Boolean =
    contains(Permissions.VIRTUAL_OFFICE_MANAGE)
