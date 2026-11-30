package uz.hokimiyat.core.data.repository

import android.content.Context
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import uz.hokimiyat.core.common.result.Result
import uz.hokimiyat.core.common.result.resultOf
import uz.hokimiyat.core.data.cache.NetworkBoundResource
import uz.hokimiyat.core.data.mapper.toEntity
import uz.hokimiyat.core.database.dao.TaskDao
import uz.hokimiyat.core.database.entity.TaskEntity
import uz.hokimiyat.core.database.entity.TaskWithAssignees
import uz.hokimiyat.core.network.api.AssigneeStatusUpdateBody
import uz.hokimiyat.core.network.api.AssigneesUpdateBody
import uz.hokimiyat.core.network.api.BlockerCreateBody
import uz.hokimiyat.core.network.api.BlockerDto
import uz.hokimiyat.core.network.api.DeadlineRequestCreateBody
import uz.hokimiyat.core.network.api.DeadlineRequestDecisionBody
import uz.hokimiyat.core.network.api.DeadlineRequestDto
import uz.hokimiyat.core.network.api.DescendantTaskResponseDto
import uz.hokimiyat.core.network.api.ExecutorRemovalRequestCreateBody
import uz.hokimiyat.core.network.api.ExecutorRemovalRequestDto
import uz.hokimiyat.core.network.api.TaskAncestorDto
import uz.hokimiyat.core.network.api.TaskApi
import uz.hokimiyat.core.network.api.TaskApprovalActionBody
import uz.hokimiyat.core.network.api.TaskApprovalDto
import uz.hokimiyat.core.network.api.TaskCancelBody
import uz.hokimiyat.core.network.api.TaskCascadePreviewDto
import uz.hokimiyat.core.network.api.TaskChildDto
import uz.hokimiyat.core.network.api.TaskCommentCreateBody
import uz.hokimiyat.core.network.api.TaskCommentDto
import uz.hokimiyat.core.network.api.TaskCommentListDto
import uz.hokimiyat.core.network.api.TaskCommentUpdateBody
import uz.hokimiyat.core.network.api.TaskCreateBody
import uz.hokimiyat.core.network.api.TaskReviewDto
import uz.hokimiyat.core.network.api.TaskReviewSubmitBody
import uz.hokimiyat.core.network.api.LastRejectionDto
import uz.hokimiyat.core.network.api.TaskDescendantDto
import uz.hokimiyat.core.network.api.TaskDto
import uz.hokimiyat.core.network.api.TaskFileDto
import uz.hokimiyat.core.network.api.TaskResponseCreateBody
import uz.hokimiyat.core.network.api.TaskResponseDto
import uz.hokimiyat.core.network.api.TaskStatusUpdateBody
import uz.hokimiyat.core.network.api.TaskUpdateBody

@Singleton
class TaskRepository @Inject constructor(
    private val taskApi: TaskApi,
    private val taskDao: TaskDao,
    @ApplicationContext private val context: Context,
) {

    /**
     * Cache-then-network stream of all tasks. Subsequent emissions come from
     * Room as WebSocket pushes (projects-yjc.1.4) write through the same DAO.
     */
    fun observeAll(): Flow<Result<List<TaskEntity>>> =
        object : NetworkBoundResource<List<TaskEntity>, List<TaskDto>>() {
            override fun loadFromDb(): Flow<List<TaskEntity>> = taskDao.observeAll()

            override suspend fun fetchFromNetwork(): List<TaskDto> = taskApi.list().items

            override suspend fun saveNetworkResult(api: List<TaskDto>) {
                val now = Instant.now()
                api.forEach { dto ->
                    taskDao.upsertTaskWithAssignees(
                        task = dto.toEntity(now),
                        assignees = dto.assignees.map { it.toEntity(dto.id) },
                    )
                }
            }
        }.asFlow()

    fun observeById(id: String): Flow<TaskEntity?> = taskDao.observeById(id)

    /**
     * Cache-then-network stream of tasks aggregated with their assignees.
     * Powers the list screen (P4.2) where each row renders avatar stack +
     * blocker pill alongside the task title.
     */
    fun observeAllWithAssignees(): Flow<Result<List<TaskWithAssignees>>> =
        object : NetworkBoundResource<List<TaskWithAssignees>, List<TaskDto>>() {
            override fun loadFromDb(): Flow<List<TaskWithAssignees>> =
                taskDao.observeAllWithAssignees()

            override suspend fun fetchFromNetwork(): List<TaskDto> = taskApi.list().items

            override suspend fun saveNetworkResult(api: List<TaskDto>) {
                val now = Instant.now()
                api.forEach { dto ->
                    taskDao.upsertTaskWithAssignees(
                        task = dto.toEntity(now),
                        assignees = dto.assignees.map { it.toEntity(dto.id) },
                    )
                }
            }
        }.asFlow()

    suspend fun refresh(): Result<Unit> = resultOf {
        val now = Instant.now()
        val dtos = taskApi.list().items
        dtos.forEach { dto ->
            taskDao.upsertTaskWithAssignees(
                task = dto.toEntity(now),
                assignees = dto.assignees.map { it.toEntity(dto.id) },
            )
        }
    }

    /**
     * Cache-then-network stream of one task aggregated with its assignees.
     * Powers the detail screen (P4.3): cached row renders immediately; a
     * background fetch replaces it with the freshest server state.
     */
    fun observeByIdWithAssignees(id: String): Flow<Result<TaskWithAssignees?>> =
        object : NetworkBoundResource<TaskWithAssignees?, TaskDto>() {
            override fun loadFromDb(): Flow<TaskWithAssignees?> =
                taskDao.observeByIdWithAssignees(id)

            override suspend fun fetchFromNetwork(): TaskDto = taskApi.get(id)

            override suspend fun saveNetworkResult(api: TaskDto) {
                persist(api)
            }
        }.asFlow()

    /**
     * Single-shot refetch of one task. Used after a status mutation and on
     * pull-to-refresh inside the detail screen.
     */
    suspend fun refreshOne(id: String): Result<Unit> = resultOf {
        persist(taskApi.get(id))
    }

    /**
     * Drive a backend status transition. The server enforces
     * `STATUS_TRANSITIONS`; the client gates illegal moves earlier through
     * `TaskTransitionsUseCase`. The returned task is persisted so the
     * detail + list screens both pick up the new state from Room.
     */
    suspend fun updateStatus(
        id: String,
        wireStatus: String,
        overdueReason: String? = null,
    ): Result<Unit> = resultOf {
        val dto = taskApi.updateStatus(
            id = id,
            body = TaskStatusUpdateBody(
                status = wireStatus,
                overdueReason = overdueReason?.takeIf { it.isNotBlank() },
            ),
        )
        persist(dto)
    }

    /**
     * projects-q7t9.1 — multipart upload of one attachment to a task. Caller
     * resolves the file (e.g. via [android.content.ContentResolver]) and
     * passes the raw bytes; this layer stays free of Android types so the
     * repository remains testable. Standalone uploads carry `responseId == null`;
     * the UI groups them into a TaskResponse via [createResponse].
     */
    suspend fun uploadFile(
        taskId: String,
        fileName: String,
        contentType: String?,
        bytes: ByteArray,
    ): Result<TaskFileDto> = resultOf {
        val mediaType = contentType?.toMediaTypeOrNull()
        val part = MultipartBody.Part.createFormData(
            name = "file",
            filename = fileName,
            body = bytes.toRequestBody(mediaType),
        )
        taskApi.uploadFile(id = taskId, file = part)
    }

    /**
     * projects-3dz9 — stream a TaskFile attachment to
     * `cacheDir/attachments/<taskId>/<fileId>-<safe filename>` for FileProvider
     * sharing. Mirrors `ReportRepository.downloadXlsx`: heap stays flat via
     * `ResponseBody.byteStream()`. Filename is sanitised to drop path
     * separators that a malicious server payload could inject.
     */
    suspend fun downloadAttachment(
        taskId: String,
        fileId: String,
        fileName: String,
    ): Result<File> = resultOf {
        val dir = File(context.cacheDir, "attachments/$taskId").apply { mkdirs() }
        val safeName = fileName.replace(Regex("""[/\\\s]"""), "_").take(120)
        val out = File(dir, "$fileId-$safeName")
        val body = taskApi.downloadFile(id = taskId, fileId = fileId)
        body.use { rb ->
            rb.byteStream().use { input ->
                out.outputStream().use { output ->
                    input.copyTo(output, bufferSize = COPY_BUFFER)
                }
            }
        }
        out
    }

    /**
     * projects-q7t9.1 — submit an executor work response (comment + grouped
     * attachments) while task is IN_PROGRESS. Server validates the gate and
     * returns the persisted [TaskResponseDto] with files inlined.
     */
    suspend fun createResponse(
        taskId: String,
        comment: String?,
        attachmentIds: List<String>,
    ): Result<TaskResponseDto> = resultOf {
        taskApi.createResponse(
            id = taskId,
            body = TaskResponseCreateBody(
                comment = comment?.takeIf { it.isNotBlank() },
                attachmentIds = attachmentIds,
            ),
        )
    }

    suspend fun listResponses(taskId: String): Result<List<TaskResponseDto>> = resultOf {
        taskApi.listResponses(taskId)
    }

    /**
     * samaradorlik-6fo.4 — reviewer manual re-run of the Gemini relevance
     * analysis on a response. Returns the response reset to pending.
     */
    suspend fun reanalyzeResponse(
        taskId: String,
        responseId: String,
    ): Result<TaskResponseDto> = resultOf {
        taskApi.reanalyzeResponse(id = taskId, responseId = responseId)
    }

    /**
     * projects-2jnn.5 — paginated comment thread on a task. Asc by created_at;
     * caller sets [pageSize] to the cumulative window so the screen shows
     * older messages on demand without juggling pages.
     */
    suspend fun listComments(
        taskId: String,
        page: Int = 1,
        pageSize: Int = 50,
    ): Result<TaskCommentListDto> = resultOf {
        taskApi.listComments(id = taskId, page = page, pageSize = pageSize)
    }

    /**
     * projects-2jnn.5 — append-only create. Server fans out via
     * `task.comment_created` on the per-task WS channel; the local UI inserts
     * the returned row immediately so the author doesn't wait on the round-trip.
     */
    suspend fun createComment(
        taskId: String,
        content: String,
    ): Result<TaskCommentDto> = resultOf {
        taskApi.createComment(id = taskId, body = TaskCommentCreateBody(content = content))
    }

    /**
     * samaradorlik-y03 — TASK_FLOW.md §8: executor files a removal request the
     * creator later approves/rejects. The task row is unchanged by this call
     * (status only flips once the creator decides), so no local write-through —
     * the ViewModel just surfaces success/failure. Reason must be ≥3 chars;
     * backend re-validates.
     */
    suspend fun createRemovalRequest(
        taskId: String,
        reason: String,
    ): Result<ExecutorRemovalRequestDto> = resultOf {
        taskApi.createRemovalRequest(
            id = taskId,
            body = ExecutorRemovalRequestCreateBody(reason = reason),
        )
    }

    /**
     * samaradorlik-hpj — submit the review wizard for the current user's own
     * assignment. Writes the estimate + acks on the server's TaskAssignee row;
     * the task row itself is untouched (a requested deadline only becomes a
     * PENDING deadline-request), so there is no local write-through — the
     * ViewModel just surfaces success/failure and refreshes the detail.
     *
     * Caller must pre-validate what the server also enforces: a requested
     * deadline is mutually exclusive with [deadlineAck], must be in the
     * future, and needs a reason of ≥3 chars.
     *
     * [estimate] is the EffortRange *wire* literal (e.g. `"2-3 days"`) rather
     * than the enum, because the enum lives in `:feature:tasks` and core
     * modules must not depend on feature modules.
     */
    suspend fun submitReview(
        taskId: String,
        estimate: String,
        priorityAck: Boolean,
        deadlineAck: Boolean,
        requestedDeadline: String? = null,
        deadlineReason: String? = null,
    ): Result<TaskReviewDto> = resultOf {
        taskApi.submitReview(
            id = taskId,
            body = TaskReviewSubmitBody(
                estimate = estimate,
                priorityAck = priorityAck,
                deadlineAck = deadlineAck,
                requestedDeadline = requestedDeadline,
                deadlineReason = deadlineReason,
            ),
        )
    }

    /**
     * projects-xehn — every TaskResponse from the descendant subtree of
     * [taskId], with the originating sub-task's identity and depth. Backend
     * gates this to the caller's creator chain (inclusive); non-chain
     * callers get a [Result.Failure] which the UI silently treats as
     * "section unavailable".
     */
    suspend fun descendantResponses(
        taskId: String,
    ): Result<List<DescendantTaskResponseDto>> = resultOf {
        taskApi.listDescendantResponses(taskId)
    }

    /**
     * Create a task on the server and persist the returned aggregate so
     * the list/detail screens pick it up without an extra refresh. Returns
     * the new task id so the caller can navigate straight into detail.
     */
    suspend fun create(body: TaskCreateBody): Result<String> = resultOf {
        val dto = taskApi.create(body)
        persist(dto)
        dto.id
    }

    /**
     * samaradorlik-wnk — fetch just the deadline of one task (the parent, when
     * creating a sub-task) so the create form can clamp its presets to the
     * parent window locally instead of round-tripping into a backend 400.
     * Null when the parent has no deadline (open-ended parent → no clamp).
     */
    suspend fun fetchDeadline(id: String): Result<Instant?> = resultOf {
        taskApi.get(id).deadline?.let(Instant::parse)
    }

    /**
     * projects-rl1p — fetch the immediate sub-tasks of [taskId]. Pass-through
     * to the backend; cached only in the ViewModel layer for now since the
     * tree shape changes whenever a sub-task is created or moved.
     */
    suspend fun children(taskId: String): Result<List<TaskChildDto>> = resultOf {
        taskApi.children(taskId)
    }

    /**
     * projects-rl1p — root → ... → current breadcrumb. Returns at minimum a
     * single-element list containing the task itself.
     */
    suspend fun ancestors(taskId: String): Result<List<TaskAncestorDto>> = resultOf {
        taskApi.ancestors(taskId)
    }

    /**
     * projects-r4x6 — full descendant subtree of [taskId]. Used for hierarchy
     * drill-down when the caller is an ancestor on the chain but not the
     * direct creator/assignee of the deeper sub-tasks (so they don't appear
     * in the flat list).
     */
    suspend fun descendants(taskId: String): Result<List<TaskDescendantDto>> = resultOf {
        taskApi.descendants(taskId)
    }

    /**
     * projects-l350 — pull the latest REJECTED approval for [taskId]. The
     * value lives on TaskDto but is not persisted to Room (would require a
     * schema migration for a single optional banner), so the detail
     * ViewModel reads it directly via this helper. Returns NULL when the
     * task has never been rejected.
     */
    suspend fun loadLastRejection(taskId: String): Result<LastRejectionDto?> = resultOf {
        taskApi.get(taskId).lastRejection
    }

    // --- Core web-parity mutations ---
    // Each persists the returned TaskDto (where the endpoint echoes one) so
    // the list + detail screens converge from Room without an extra refresh,
    // matching the status-mutation pattern above.

    /**
     * Edit task fields. Only non-null [body] entries are sent. Server echoes
     * the persisted task; we upsert so both screens pick up the change.
     */
    suspend fun update(id: String, body: TaskUpdateBody): Result<Unit> = resultOf {
        persist(taskApi.update(id, body))
    }

    /**
     * Replace the assignee list. Server re-validates the task-flow policy and
     * returns the fresh aggregate (assignees inlined).
     */
    suspend fun updateAssignees(
        id: String,
        assigneeIds: List<String>,
        responsibleAssigneeId: String? = null,
    ): Result<Unit> = resultOf {
        persist(
            taskApi.updateAssignees(
                id = id,
                body = AssigneesUpdateBody(assigneeIds, responsibleAssigneeId),
            ),
        )
    }

    /**
     * Executor self-updates their per-executor status. Server recomputes the
     * task BLOCKED flag and returns the aggregate.
     */
    suspend fun updateAssigneeStatus(
        taskId: String,
        userId: String,
        status: String,
    ): Result<Unit> = resultOf {
        persist(
            taskApi.updateAssigneeStatus(
                id = taskId,
                userId = userId,
                body = AssigneeStatusUpdateBody(status),
            ),
        )
    }

    /**
     * Cancel a task (cascades to descendants). Preview first with
     * [cancelCascadePreview] so the UI can warn about the affected subtree.
     */
    suspend fun cancel(id: String, reason: String? = null): Result<Unit> = resultOf {
        persist(taskApi.cancel(id, TaskCancelBody(reason?.takeIf { it.isNotBlank() })))
    }

    suspend fun cancelCascadePreview(id: String): Result<List<TaskCascadePreviewDto>> = resultOf {
        taskApi.cancelCascadePreview(id)
    }

    suspend fun listApprovals(id: String): Result<List<TaskApprovalDto>> = resultOf {
        taskApi.listApprovals(id)
    }

    /**
     * Approve at the caller's pending level. The task itself may transition to
     * COMPLETED server-side; [refreshOne] afterwards to pull the new status.
     */
    suspend fun approve(id: String, reason: String? = null): Result<TaskApprovalDto> = resultOf {
        taskApi.approve(id, TaskApprovalActionBody(reason?.takeIf { it.isNotBlank() }))
    }

    /** Reject the approval; server reverts the task to IN_PROGRESS. `reason` required. */
    suspend fun reject(id: String, reason: String): Result<TaskApprovalDto> = resultOf {
        taskApi.reject(id, TaskApprovalActionBody(reason))
    }

    suspend fun listFiles(taskId: String): Result<List<TaskFileDto>> = resultOf {
        taskApi.listFiles(taskId)
    }

    suspend fun deleteFile(taskId: String, fileId: String): Result<Unit> = resultOf {
        taskApi.deleteFile(taskId, fileId)
    }

    /** Edit own comment inside the 5-minute window; server returns 410 once closed. */
    suspend fun updateComment(
        taskId: String,
        commentId: String,
        content: String,
    ): Result<TaskCommentDto> = resultOf {
        taskApi.updateComment(taskId, commentId, TaskCommentUpdateBody(content))
    }

    suspend fun deleteComment(taskId: String, commentId: String): Result<Unit> = resultOf {
        taskApi.deleteComment(taskId, commentId)
    }

    /**
     * Raise a blocker. When [pauseDeadline] the server sets BLOCKED and pauses
     * the deadline clock; the detail screen should [refreshOne] to reflect the
     * new flag + paused-minutes.
     */
    suspend fun createBlocker(
        taskId: String,
        type: String,
        description: String,
        pauseDeadline: Boolean,
    ): Result<BlockerDto> = resultOf {
        taskApi.createBlocker(
            BlockerCreateBody(
                type = type,
                description = description,
                taskId = taskId,
                pauseDeadline = pauseDeadline,
            ),
        )
    }

    suspend fun resolveBlocker(blockerId: String): Result<BlockerDto> = resultOf {
        taskApi.resolveBlocker(blockerId)
    }

    /** Executor proposes a new deadline (one PENDING per task, server-enforced). */
    suspend fun createDeadlineRequest(
        taskId: String,
        newDeadline: String,
        reason: String,
    ): Result<DeadlineRequestDto> = resultOf {
        taskApi.createDeadlineRequest(
            id = taskId,
            body = DeadlineRequestCreateBody(newDeadline = newDeadline, reason = reason),
        )
    }

    suspend fun listDeadlineRequests(
        status: String? = null,
        taskId: String? = null,
    ): Result<List<DeadlineRequestDto>> = resultOf {
        taskApi.listDeadlineRequests(status = status, taskId = taskId)
    }

    suspend fun getDeadlineRequest(id: String): Result<DeadlineRequestDto> = resultOf {
        taskApi.getDeadlineRequest(id)
    }

    suspend fun approveDeadlineRequest(
        id: String,
        decisionReason: String? = null,
    ): Result<DeadlineRequestDto> = resultOf {
        taskApi.approveDeadlineRequest(
            id = id,
            body = DeadlineRequestDecisionBody(decisionReason?.takeIf { it.isNotBlank() }),
        )
    }

    suspend fun rejectDeadlineRequest(
        id: String,
        decisionReason: String? = null,
    ): Result<DeadlineRequestDto> = resultOf {
        taskApi.rejectDeadlineRequest(
            id = id,
            body = DeadlineRequestDecisionBody(decisionReason?.takeIf { it.isNotBlank() }),
        )
    }

    private suspend fun persist(dto: TaskDto) {
        val now = Instant.now()
        taskDao.upsertTaskWithAssignees(
            task = dto.toEntity(now),
            assignees = dto.assignees.map { it.toEntity(dto.id) },
        )
    }

    private companion object {
        const val COPY_BUFFER = 64 * 1024
    }
}
