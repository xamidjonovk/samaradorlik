package uz.hokimiyat.feature.initiative.ui.create

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.InitiativeRepository

@HiltViewModel
class InitiativeCreateViewModel @Inject constructor(
    private val repository: InitiativeRepository,
    @ApplicationContext private val context: Context,
) : ViewModel() {

    private val _state = MutableStateFlow(InitiativeCreateUiState())
    val state: StateFlow<InitiativeCreateUiState> = _state.asStateFlow()

    fun onTitleChanged(value: String) {
        _state.update { it.copy(title = value, titleError = null, submitError = null) }
    }

    fun onBodyChanged(value: String) {
        _state.update { it.copy(body = value) }
    }

    /**
     * Called when the user confirms files from the system picker.
     * Validates per-type size limits before adding to the pending list.
     * Duplicates (same URI) are silently ignored.
     */
    fun onFilesPicked(uris: List<Uri>) {
        if (uris.isEmpty()) return
        val existing = _state.value.pendingFiles.map { it.uri }.toSet()
        val errors = mutableListOf<String>()
        val resolved = mutableListOf<PendingInitiativeFile>()
        for (uri in uris) {
            if (uri.toString() in existing) continue
            val (name, contentType, sizeBytes) = resolveFileMeta(uri)
            val limitError = checkInitiativeSizeLimit(contentType, sizeBytes)
            if (limitError != null) {
                errors.add("$name: $limitError")
                continue
            }
            resolved.add(
                PendingInitiativeFile(
                    uri = uri.toString(),
                    name = name,
                    sizeBytes = sizeBytes,
                    contentType = contentType,
                ),
            )
        }
        _state.update {
            it.copy(
                pendingFiles = it.pendingFiles + resolved,
                fileError = errors.firstOrNull(),
            )
        }
    }

    fun onFileRemoved(uri: String) {
        _state.update { it.copy(pendingFiles = it.pendingFiles.filterNot { f -> f.uri == uri }) }
    }

    /**
     * Create the initiative (title + body), then upload queued files one by one.
     * On any failure the initiative id is preserved so the user can retry
     * uploads from the detail screen.
     */
    fun submit() {
        val s = _state.value
        if (s.isSubmitting) return
        val titleTrim = s.title.trim()
        if (titleTrim.length < TITLE_MIN) {
            _state.update { it.copy(titleError = TitleError.TooShort) }
            return
        }
        _state.update { it.copy(isSubmitting = true, submitError = null) }
        viewModelScope.launch {
            repository.create(title = titleTrim, body = s.body.trim().takeIf { it.isNotBlank() })
                .onSuccess { dto ->
                    val createdId = dto.id
                    // Upload queued files; failures are non-fatal for the draft
                    for (file in s.pendingFiles) {
                        _state.update { it.copy(uploadingFileUri = file.uri) }
                        repository.uploadFile(
                            initiativeId = createdId,
                            fileUri = Uri.parse(file.uri),
                        )
                        // Silently ignore per-file upload failures — the user can
                        // re-upload from the detail screen on the draft.
                    }
                    _state.update {
                        it.copy(isSubmitting = false, uploadingFileUri = null, createdId = createdId)
                    }
                }
                .onFailure { err ->
                    _state.update { it.copy(isSubmitting = false, submitError = err) }
                }
        }
    }

    fun onNavigationConsumed() {
        _state.update { it.copy(createdId = null) }
    }

    private fun resolveFileMeta(uri: Uri): Triple<String, String?, Long> {
        val resolver = context.contentResolver
        var name: String? = null
        var size = 0L
        runCatching {
            resolver.query(uri, null, null, null, null)?.use { cursor ->
                if (cursor.moveToFirst()) {
                    val ni = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    val si = cursor.getColumnIndex(OpenableColumns.SIZE)
                    if (ni >= 0 && !cursor.isNull(ni)) name = cursor.getString(ni)
                    if (si >= 0 && !cursor.isNull(si)) size = cursor.getLong(si)
                }
            }
        }
        val safeName = name ?: uri.lastPathSegment ?: "file"
        return Triple(safeName, resolver.getType(uri), size)
    }

    private companion object {
        const val TITLE_MIN = 3
    }
}
