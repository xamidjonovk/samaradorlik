package uz.hokimiyat.core.data.repository

import javax.inject.Inject
import javax.inject.Singleton
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.network.api.PermissionsApi

/**
 * Repository for the caller's effective permissions (GET /me/permissions).
 * Wraps [PermissionsApi] in [resultOf] so callers see [Result] — never raw
 * exceptions. Returns the keys as a [Set] for O(1) membership checks, matching
 * the web `usePermissions` hook.
 */
@Singleton
class PermissionsRepository @Inject constructor(
    private val api: PermissionsApi,
) {

    /** Fetch the caller's effective permission keys. */
    suspend fun fetch(): Result<Set<String>> = resultOf {
        api.myPermissions().permissions.toSet()
    }
}
