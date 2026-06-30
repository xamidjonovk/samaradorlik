package uz.hokimiyat.feature.initiative.ui.detail

import uz.hokimiyat.core.common.error.AppError
import uz.hokimiyat.core.network.api.InitiativeFileDto
import uz.hokimiyat.core.network.api.InitiativeShareDto
import uz.hokimiyat.feature.initiative.domain.InitiativeStatus

/** Screen state for [InitiativeDetailScreen]. */
data class InitiativeDetailUiState(
    val initiative: InitiativeDetailModel? = null,
    val isLoading: Boolean = true,
    val isRefreshing: Boolean = false,
    val error: AppError? = null,
    // ─── Action states ────────────────────────────────────────────────────────
    /** True while a submit/decide/share action is in flight. */
    val isActioning: Boolean = false,
    val actionError: AppError? = null,
    // ─── Decide panel (dept head, status = new) ───────────────────────────────
    /** Whether the decide (approve/reject) panel is visible. */
    val showDecidePanel: Boolean = false,
    val decideReason: String = "",
    // ─── Share panel (dept head, status = approved) ───────────────────────────
    val showSharePanel: Boolean = false,
    val shareDepartmentIds: List<String> = emptyList(),
    val shareUserIds: List<String> = emptyList(),
    // ─── File upload (initiative:manage_files) ────────────────────────────────
    val isUploadingFile: Boolean = false,
    val uploadError: AppError? = null,
    // ─── File download ────────────────────────────────────────────────────────
    val downloadingFileId: String? = null,
    val openFilePath: String? = null,
    val downloadError: AppError? = null,
)

data class InitiativeDetailModel(
    val id: String,
    val title: String,
    val body: String?,
    val status: InitiativeStatus,
    val creatorUserId: String,
    val creatorName: String?,
    val fileCount: Int,
    val files: List<InitiativeFileDto>,
    val shares: List<InitiativeShareDto>,
    val createdAt: String,
    val updatedAt: String,
    // ─── UI permissions derived from server data + caller role ────────────────
    /** Caller is the creator and status is `draft` → can submit. */
    val canSubmit: Boolean,
    /** Caller is a dept head and status is `new` → can approve/reject. */
    val canDecide: Boolean,
    /** Caller has `initiative:share` and status is `approved` → can share. */
    val canShare: Boolean,
    /** Caller has `initiative:manage_files` → can upload files. */
    val canUpload: Boolean,
)
