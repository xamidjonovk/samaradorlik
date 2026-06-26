package uz.hokimiyat.feature.virtualoffice.ui

import android.content.Context
import android.media.MediaRecorder
import android.os.Build
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.result.onFailure
import uz.hokimiyat.core.common.result.onSuccess
import uz.hokimiyat.core.data.repository.VirtualOfficeRepository
import uz.hokimiyat.core.network.api.VirtualOfficeMessageDto
import uz.hokimiyat.core.network.api.VirtualOfficeSessionDto
import uz.hokimiyat.core.network.api.VirtualOfficeTaskDto

@HiltViewModel
class VirtualOfficeViewModel @Inject constructor(
    private val repository: VirtualOfficeRepository,
    @ApplicationContext private val context: Context,
) : ViewModel() {

    private val _state = MutableStateFlow(VirtualOfficeUiState())
    val state: StateFlow<VirtualOfficeUiState> = _state.asStateFlow()

    private var mediaRecorder: MediaRecorder? = null
    private var recordingFile: File? = null

    // ─────────────────────────────────────────────────────────────────────────
    // Text chat
    // ─────────────────────────────────────────────────────────────────────────

    fun onChatDraftChanged(value: String) {
        _state.update { it.copy(chatDraft = value, error = null) }
    }

    fun sendChat() {
        val text = _state.value.chatDraft.trim()
        if (text.isBlank() || _state.value.isSending) return

        // Append an optimistic "user" bubble immediately.
        val userMessage = ChatMessage(
            key = "user-${System.currentTimeMillis()}",
            role = "user",
            name = "Siz",
            text = text,
            ts = "",
            taskId = null,
            side = BubbleSide.Own,
        )
        _state.update {
            it.copy(
                messages = it.messages + userMessage,
                chatDraft = "",
                isSending = true,
                error = null,
            )
        }

        viewModelScope.launch {
            repository.postChat(text)
                .onSuccess { session -> applySession(session) }
                .onFailure { err -> _state.update { it.copy(isSending = false, error = err) } }
        }
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Audio recording
    // ─────────────────────────────────────────────────────────────────────────

    /**
     * Begin microphone recording. Creates a temp m4a file in cacheDir and
     * starts the [MediaRecorder]. The caller must have RECORD_AUDIO permission
     * before calling this — [VirtualOfficeRoute] gates on it via
     * [rememberLauncherForActivityResult].
     */
    fun startRecording() {
        if (_state.value.isRecording || _state.value.isSending) return

        val file = File(context.cacheDir, "vo_recording_${System.currentTimeMillis()}.m4a")
        recordingFile = file

        @Suppress("DEPRECATION")
        val recorder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            MediaRecorder(context)
        } else {
            MediaRecorder()
        }

        recorder.apply {
            setAudioSource(MediaRecorder.AudioSource.MIC)
            setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            setAudioSamplingRate(44100)
            setAudioEncodingBitRate(128_000)
            setOutputFile(file.absolutePath)
            prepare()
            start()
        }

        mediaRecorder = recorder
        _state.update { it.copy(isRecording = true, error = null) }
    }

    /**
     * Stop recording, then immediately upload the captured bytes.
     * Cleans up the temp file regardless of upload outcome.
     */
    fun stopRecording() {
        val recorder = mediaRecorder ?: return
        val file = recordingFile ?: return

        try {
            recorder.stop()
        } catch (_: Exception) {
            // stop() can throw if start() never emitted a frame — treat as
            // empty recording and bail out without uploading.
            recorder.release()
            mediaRecorder = null
            recordingFile = null
            file.delete()
            _state.update { it.copy(isRecording = false) }
            return
        }

        recorder.release()
        mediaRecorder = null
        recordingFile = null

        _state.update { it.copy(isRecording = false, isSending = true, error = null) }

        viewModelScope.launch {
            val bytes = try {
                file.readBytes()
            } finally {
                file.delete()
            }

            repository.uploadAudio(
                fileName = file.name,
                contentType = "audio/mp4",
                bytes = bytes,
            )
                .onSuccess { session ->
                    applySession(session)
                }
                .onFailure { err ->
                    _state.update { it.copy(isSending = false, error = err) }
                }
        }
    }

    // ─────────────────────────────────────────────────────────────────────────
    // Session result mapping
    // ─────────────────────────────────────────────────────────────────────────

    /**
     * Merge a completed [VirtualOfficeSessionDto] into the current UI state.
     * Only the server-emitted messages from this session are appended —
     * the optimistic "user" bubble added in [sendChat] is already in the list.
     * For audio sessions there is no optimistic bubble, so all messages
     * (including the user turn) are appended.
     */
    private fun applySession(session: VirtualOfficeSessionDto) {
        // For audio sessions append all messages including the user turn (we
        // had no optimistic bubble). For text sessions the user bubble was
        // already appended optimistically, so skip messages with role "user".
        val isAudio = session.sourceType == "audio"
        val newMessages = session.messages
            .filter { msg -> isAudio || msg.role != "user" }
            .mapIndexed { index, dto -> dto.toChatMessage(session.id, index) }

        _state.update { current ->
            current.copy(
                messages = current.messages + newMessages,
                tasks = session.tasks.map { it.toGeneratedTask() },
                transcript = session.transcript,
                isSending = false,
                error = null,
            )
        }
    }

    override fun onCleared() {
        super.onCleared()
        mediaRecorder?.release()
        mediaRecorder = null
        recordingFile?.delete()
        recordingFile = null
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// DTO → UI model mappers (private helpers at file level)
// ─────────────────────────────────────────────────────────────────────────────

private fun VirtualOfficeMessageDto.toChatMessage(sessionId: String, index: Int): ChatMessage =
    ChatMessage(
        key = "$sessionId-$index-$role",
        role = role,
        name = name,
        text = text,
        ts = ts,
        taskId = taskId,
        side = if (role == "user") BubbleSide.Own else BubbleSide.Agent,
    )

private fun VirtualOfficeTaskDto.toGeneratedTask(): GeneratedTask =
    GeneratedTask(
        id = id,
        title = title,
        description = description,
        priority = priority,
        assigneeId = assigneeId,
        assigneeName = assigneeName,
        deadline = deadline,
    )
