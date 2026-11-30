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
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import uz.hokimiyat.core.common.error.toAppError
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
    // Tracks the in-flight upload coroutine so dismissVoiceOverlay can cancel
    // it and prevent a late applySession from re-opening the overlay.
    private var uploadJob: Job? = null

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
        _state.update { it.copy(isRecording = true, error = null, voiceStage = VoiceStage.Recording) }
    }

    /**
     * Stop recording, then immediately upload the captured bytes.
     * Cleans up the temp file regardless of upload outcome.
     *
     * Stage transitions:
     *   Recording → Uploading (this function)
     *   Uploading → Processing (once bytes are in flight)
     *   Processing → Done (on success)
     *   Processing → Background (on [AppError.Timeout] — server still likely working)
     *   Processing → Error (on genuine 4xx/5xx or other non-timeout failure)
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
            _state.update { it.copy(isRecording = false, voiceStage = VoiceStage.Idle) }
            return
        }

        recorder.release()
        mediaRecorder = null
        recordingFile = null

        _state.update {
            it.copy(
                isRecording = false,
                isSending = true,
                error = null,
                voiceStage = VoiceStage.Uploading,
            )
        }

        // BUG-2 fix: store the Job so dismissVoiceOverlay can cancel it and
        // prevent a late applySession from re-opening the overlay after dismiss.
        uploadJob = viewModelScope.launch {
            try {
                // BUG-1 fix: file.readBytes() and any other pre-network work is
                // inside this try/catch so an IOException (e.g. temp file already
                // deleted by the OS, out of storage) never leaves the coroutine
                // with isSending=true / voiceStage=Uploading locked forever.
                // The MediaRecorder and recordingFile references were already
                // cleared above (before the launch) so there is no leak here.
                val bytes = try {
                    file.readBytes()
                } finally {
                    // Delete the temp file regardless of readBytes outcome.
                    file.delete()
                }

                // Advance to Processing once bytes are ready for the network call.
                _state.update { it.copy(voiceStage = VoiceStage.Processing) }

                repository.uploadAudio(
                    fileName = file.name,
                    contentType = "audio/mp4",
                    bytes = bytes,
                )
                    .onSuccess { session ->
                        applySession(session)
                        // voiceStage is set to Done inside applySession for audio sessions.
                    }
                    .onFailure { err ->
                        // Timeout means the server is still running the Gemini STT + LLM
                        // pipeline — it did NOT fail, it just took longer than our 120 s
                        // extended client timeout.  Surface an optimistic "background" state
                        // instead of a hard error so the user is not alarmed.  Any genuine
                        // 4xx/5xx or unexpected exception falls through to Error.
                        val nextStage = if (err is uz.hokimiyat.core.common.error.AppError.Timeout) {
                            VoiceStage.Background
                        } else {
                            VoiceStage.Error
                        }
                        _state.update {
                            it.copy(
                                isSending = false,
                                error = if (nextStage == VoiceStage.Error) err else null,
                                voiceStage = nextStage,
                            )
                        }
                    }
            } catch (e: Exception) {
                // CancellationException is re-thrown by the coroutine machinery
                // automatically; we only reach here for genuine errors (IOException
                // from readBytes, etc.). Map to AppError.Unknown and surface Error
                // stage so the overlay is dismissable, not frozen.
                if (e is kotlinx.coroutines.CancellationException) throw e
                _state.update {
                    it.copy(
                        isSending = false,
                        voiceStage = VoiceStage.Error,
                        error = e.toAppError(),
                    )
                }
            }
        }
    }

    /**
     * Dismiss the voice-capture overlay and reset [voiceStage] back to [VoiceStage.Idle].
     * Call this when the user taps the close/done button on the overlay.
     *
     * BUG-2 fix: cancels any in-flight upload coroutine before resetting state so
     * a late [applySession] callback cannot re-open the overlay on a screen the
     * user already left. The [resultOf] wrapper inside [uploadAudio] re-throws
     * [kotlinx.coroutines.CancellationException] so cancellation propagates cleanly.
     */
    fun dismissVoiceOverlay() {
        uploadJob?.cancel()
        uploadJob = null
        _state.update { it.copy(voiceStage = VoiceStage.Idle, isSending = false, error = null) }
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
                // Audio sessions drive the overlay feedback loop — mark Done so
                // the overlay shows the generated task cards. Text sessions use
                // the main chat thread, so keep voiceStage at Idle.
                voiceStage = if (isAudio) VoiceStage.Done else current.voiceStage,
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
