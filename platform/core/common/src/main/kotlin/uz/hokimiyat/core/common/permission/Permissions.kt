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

    // ─── Initiative ───────────────────────────────────────────────────────────
    // Default-granted to all roles per the Initiative Module Plan spec.
    // Admin may restrict via the permission panel.

    /** See panel + own/shared initiatives. Default: all roles. */
    const val INITIATIVE_VIEW = "initiative:view"

    /** Create + submit own initiatives. Default: all roles. */
    const val INITIATIVE_CREATE = "initiative:create"

    /** Approve / reject (dept-head action). Default: bolim_boshlighi, rahbar, super_admin. */
    const val INITIATIVE_APPROVE = "initiative:approve"

    /** Share an approved initiative read-only. Default: bolim_boshlighi, rahbar, super_admin. */
    const val INITIATIVE_SHARE = "initiative:share"

    /** Upload / delete files on own draft. Default: all roles. */
    const val INITIATIVE_MANAGE_FILES = "initiative:manage_files"
}

/** True when the caller may open the virtual office. */
fun Set<String>.canViewVirtualOffice(): Boolean =
    contains(Permissions.VIRTUAL_OFFICE_VIEW)

/** True when the caller may create tasks via voice/chat in the virtual office. */
fun Set<String>.canManageVirtualOffice(): Boolean =
    contains(Permissions.VIRTUAL_OFFICE_MANAGE)

// ─── Initiative permission helpers ───────────────────────────────────────────

/** True when the caller may view the Initiatives panel and their own/shared initiatives. */
fun Set<String>.canViewInitiative(): Boolean =
    contains(Permissions.INITIATIVE_VIEW)

/** True when the caller may create and submit their own initiatives. */
fun Set<String>.canCreateInitiative(): Boolean =
    contains(Permissions.INITIATIVE_CREATE)

/** True when the caller may approve or reject initiatives (dept-head gate). */
fun Set<String>.canApproveInitiative(): Boolean =
    contains(Permissions.INITIATIVE_APPROVE)

/** True when the caller may share an approved initiative read-only with others. */
fun Set<String>.canShareInitiative(): Boolean =
    contains(Permissions.INITIATIVE_SHARE)

/** True when the caller may upload files on an initiative (backend gates POST /files on this alone). */
fun Set<String>.canManageInitiativeFiles(): Boolean =
    contains(Permissions.INITIATIVE_MANAGE_FILES)
