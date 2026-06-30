package uz.hokimiyat.core.network.api

import kotlinx.serialization.Serializable
import retrofit2.http.GET

/**
 * Effective-permissions endpoint — mirrors the web `usePermissions` hook
 * (GET /me/permissions). Returns the caller's resolved permission keys
 * (role grants ∪ per-user overrides), e.g. `["virtual_office:view", ...]`.
 *
 * Mobile gates the virtual-office tab and voice/chat task creation on the
 * `virtual_office:view` / `virtual_office:manage` keys so access tracks the
 * same backend RBAC as the web client (including per-user overrides), rather
 * than the cached login `role` string alone.
 */
interface PermissionsApi {

    @GET("me/permissions")
    suspend fun myPermissions(): MePermissionsResponse
}

@Serializable
data class MePermissionsResponse(
    val permissions: List<String> = emptyList(),
)
