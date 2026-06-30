package uz.hokimiyat.feature.initiative.ui.detail

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.permission.canApproveInitiative
import uz.hokimiyat.core.common.permission.canManageInitiativeFiles
import uz.hokimiyat.core.common.permission.canShareInitiative
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.AuthRepository
import uz.hokimiyat.core.data.repository.InitiativeRepository
import uz.hokimiyat.core.data.repository.PermissionsRepository
import uz.hokimiyat.core.network.api.InitiativeDto
import uz.hokimiyat.feature.initiative.domain.InitiativeStatus
import uz.hokimiyat.feature.initiative.domain.InitiativeTransitionsUseCase

@HiltViewModel
class InitiativeDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val repository: InitiativeRepository,
    private val transitions: InitiativeTransitionsUseCase,
    private val authRepository: AuthRepository,
    private val permissionsRepository: PermissionsRepository,
) : ViewModel() {

    private val initiativeId: String = checkNotNull(savedStateHandle[ARG_ID]) {
        "InitiativeDetailViewModel requires \"$ARG_ID\" in SavedStateHandle"
    }

    private val _state = MutableStateFlow(InitiativeDetailUiState())
    val state: StateFlow<InitiativeDetailUiState> = _state.asStateFlow()

    /** Current viewer's id — used to determine creator-ownership. */
    private var viewerId: String? = null

    /** Caller's current permission set — resolved once at init. */
    private var viewerPermissions: Set<String> = emptySet()

    init {
        viewModelScope.launch {
            val user = authRepository.currentUser()
            viewerId = user?.id
            // Resolve effective grants (role + per-user overrides) before gating
            // decide/share/upload — backend is the source of truth via /me/permissions.
            permissionsRepository.fetch().onSuccess { perms -> viewerPermissions = perms }
            // (Re)build the model now that perms are known. If load() already ran
            // and set an initiative, re-derive its capability flags.
            _state.value.initiative?.let { rederiveCapabilities() }
        }
        load()
    }

    fun refresh() {
        if (_state.value.isRefreshing) return
        _state.update { it.copy(isRefreshing = true) }
        load()
    }

    // ─── Creator: submit draft ────────────────────────────────────────────────

    fun submit() {
        if (_state.value.isActioning) return
        _state.update { it.copy(isActioning = true, actionError = null) }
        viewModelScope.launch {
            repository.submit(initiativeId)
                .onSuccess { dto -> applyUpdate(dto) }
                .onFailure { err -> _state.update { it.copy(isActioning = false, actionError = err) } }
        }
    }

    // ─── Dept head: decide ────────────────────────────────────────────────────

    fun onShowDecidePanel(visible: Boolean) {
        _state.update { it.copy(showDecidePanel = visible, decideReason = "") }
    }

    fun onDecideReasonChanged(reason: String) {
        _state.update { it.copy(decideReason = reason) }
    }

    fun decide(decision: String) {
        if (_state.value.isActioning) return
        val reason = _state.value.decideReason.trim().takeIf { it.isNotBlank() }
        _state.update { it.copy(isActioning = true, actionError = null, showDecidePanel = false) }
        viewModelScope.launch {
            repository.decide(id = initiativeId, decision = decision, reason = reason)
                .onSuccess { dto -> applyUpdate(dto) }
                .onFailure { err -> _state.update { it.copy(isActioning = false, actionError = err) } }
        }
    }

    // ─── Share panel ─────────────────────────────────────────────────────────

    fun onShowSharePanel(visible: Boolean) {
        _state.update { it.copy(showSharePanel = visible) }
    }

    fun onShareDepartmentToggle(deptId: String) {
        _state.update { s ->
            val next = s.shareDepartmentIds.toMutableList()
            if (!next.remove(deptId)) next.add(deptId)
            s.copy(shareDepartmentIds = next)
        }
    }

    fun onShareUserToggle(userId: String) {
        _state.update { s ->
            val next = s.shareUserIds.toMutableList()
            if (!next.remove(userId)) next.add(userId)
            s.copy(shareUserIds = next)
        }
    }

    fun submitShare() {
        val s = _state.value
        if (s.isActioning) return
        if (s.shareDepartmentIds.isEmpty() && s.shareUserIds.isEmpty()) return
        _state.update { it.copy(isActioning = true, actionError = null, showSharePanel = false) }
        viewModelScope.launch {
            repository.share(
                id = initiativeId,
                departmentIds = s.shareDepartmentIds,
                userIds = s.shareUserIds,
            )
                .onSuccess { dto -> applyUpdate(dto) }
                .onFailure { err -> _state.update { it.copy(isActioning = false, actionError = err) } }
        }
    }

    // ─── File upload (initiative:manage_files) ─────────────────────────────────

    fun uploadFile(uri: android.net.Uri) {
        if (_state.value.isUploadingFile) return
        _state.update { it.copy(isUploadingFile = true, uploadError = null) }
        viewModelScope.launch {
            repository.uploadFile(initiativeId = initiativeId, fileUri = uri)
                .onSuccess {
                    _state.update { it.copy(isUploadingFile = false) }
                    refresh()
                }
                .onFailure { err ->
                    _state.update { it.copy(isUploadingFile = false, uploadError = err) }
                }
        }
    }

    // ─── File download ────────────────────────────────────────────────────────

    fun onDownloadFile(fileId: String, fileName: String) {
        if (_state.value.downloadingFileId != null) return
        _state.update { it.copy(downloadingFileId = fileId, downloadError = null) }
        viewModelScope.launch {
            repository.downloadFile(
                initiativeId = initiativeId,
                fileId = fileId,
                fileName = fileName,
            )
                .onSuccess { file ->
                    _state.update {
                        it.copy(
                            downloadingFileId = null,
                            openFilePath = file.absolutePath,
                        )
                    }
                }
                .onFailure { err ->
                    _state.update { it.copy(downloadingFileId = null, downloadError = err) }
                }
        }
    }

    fun consumeOpenFile() {
        _state.update { it.copy(openFilePath = null) }
    }

    // ─── Internal ─────────────────────────────────────────────────────────────

    private fun load() {
        _state.update { it.copy(isLoading = it.initiative == null) }
        viewModelScope.launch {
            // Re-fetch the single initiative via the list endpoint scoped to mine.
            // A dedicated GET /{id} endpoint would be cleaner; use list + filter
            // until a detail endpoint is confirmed on the backend spec.
            repository.list(page = 1, pageSize = 1, scope = "mine")
                .onSuccess { listDto ->
                    // Try finding by id in the first page; if not found fall back to kpi page.
                    // Backend should expose GET /initiative/{id} — this is a best-effort impl.
                    val found = listDto.items.firstOrNull { it.id == initiativeId }
                    if (found != null) {
                        applyUpdate(found)
                    } else {
                        // Fetch a broader page to find the specific initiative.
                        repository.list(page = 1, pageSize = 100, scope = "mine")
                            .onSuccess { broadDto ->
                                broadDto.items.firstOrNull { it.id == initiativeId }
                                    ?.let { applyUpdate(it) }
                            }
                    }
                }
                .onFailure { err ->
                    _state.update { it.copy(isLoading = false, isRefreshing = false, error = err) }
                }
        }
    }

    private fun applyUpdate(dto: InitiativeDto) {
        val status = InitiativeStatus.fromWire(dto.status) ?: InitiativeStatus.Draft
        val callerId = viewerId
        val isCreator = callerId != null && callerId == dto.creatorUserId
        val model = InitiativeDetailModel(
            id = dto.id,
            title = dto.title,
            body = dto.body?.takeIf { it.isNotBlank() },
            status = status,
            creatorUserId = dto.creatorUserId,
            creatorName = dto.creator?.fullName,
            fileCount = dto.fileCount,
            files = dto.files,
            shares = dto.shares,
            createdAt = dto.createdAt,
            updatedAt = dto.updatedAt,
            canSubmit = isCreator && transitions.canCreatorSubmit(status),
            // Decide/share require both the RBAC grant AND a valid status
            // transition — mirrors the backend `initiative:approve` / `:share`
            // guards. Status alone is not enough; a plain viewer must not see them.
            canDecide = viewerPermissions.canApproveInitiative() &&
                transitions.canDeptHeadDecide(status),
            canShare = viewerPermissions.canShareInitiative() &&
                transitions.canShare(status),
            // Upload gates on `manage_files` alone (backend POST /files has no
            // owner/draft requirement).
            canUpload = viewerPermissions.canManageInitiativeFiles(),
        )
        _state.update {
            it.copy(
                initiative = model,
                isLoading = false,
                isRefreshing = false,
                isActioning = false,
                error = null,
            )
        }
    }

    /** Re-derive capability flags on the loaded initiative after perms arrive. */
    private fun rederiveCapabilities() {
        val current = _state.value.initiative ?: return
        val status = current.status
        val isCreator = viewerId != null && viewerId == current.creatorUserId
        _state.update {
            it.copy(
                initiative = current.copy(
                    canSubmit = isCreator && transitions.canCreatorSubmit(status),
                    canDecide = viewerPermissions.canApproveInitiative() &&
                        transitions.canDeptHeadDecide(status),
                    canShare = viewerPermissions.canShareInitiative() &&
                        transitions.canShare(status),
                    canUpload = viewerPermissions.canManageInitiativeFiles(),
                ),
            )
        }
    }

    private companion object {
        const val ARG_ID = "id"
    }
}
