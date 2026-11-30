package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.MultipartBody
import okhttp3.ResponseBody
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query
import retrofit2.http.Streaming

/**
 * Read + status-mutation surface used by `TaskRepository`. Richer mutations
 * (create, blockers, deadline requests) live in dedicated APIs.
 */
interface TaskApi {

    /**
     * Backend now returns a paginated envelope (`{items, total, page, page_size}`)
     * — pre-pagination clients that decoded `List<TaskDto>` failed with
     * `Unexpected JSON token … expected start of array`. Mirrors
     * `NotificationListDto`.
     */
    @GET("tasks")
    suspend fun list(
        @Query("status") status: String? = null,
        @Query("department_id") departmentId: String? = null,
        /**
         * Web-parity filters (`shared/src/api/index.ts`): the web client
         * drives the same `GET /tasks` with priority/type/assignee/search/
         * deadline-range/needs-review filters. Mobile only sent status+scope,
         * so its list couldn't sort or search the same way — these close that
         * gap. All optional; omitted (`null`) params are dropped from the query.
         */
        @Query("priority") priority: String? = null,
        @Query("type") type: String? = null,
        @Query("assignee_id") assigneeId: String? = null,
        @Query("search") search: String? = null,
        @Query("deadline_from") deadlineFrom: String? = null,
        @Query("deadline_to") deadlineTo: String? = null,
        @Query("needs_review") needsReview: Boolean? = null,
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = DEFAULT_PAGE_SIZE,
        /**
         * projects-r4x6 — visibility scope for the flat list. Defaults to
         * `mine` (creator OR assignee only) so callers don't see sub-tasks
         * delegated further down the chain. Elevated roles can opt in to
         * `department` or `all` to widen the result set.
         */
        @Query("scope") scope: String = "mine",
    ): TaskListDto

    @GET("tasks/{id}")
    suspend fun get(@Path("id") id: String): TaskDto

    /**
     * Drive the backend `STATUS_TRANSITIONS` gate. Server returns the freshly
     * persisted task — the repository upserts it so cache + UI converge in
     * one round trip. `overdue_reason` is required for transitions to or
     * from `overdue` (see `TaskTransitionsUseCase.needsReason`).
     */
    @POST("tasks/{id}/status")
    suspend fun updateStatus(
        @Path("id") id: String,
        @Body body: TaskStatusUpdateBody,
    ): TaskDto

    /**
     * projects-q7t9.1 — multipart upload of an attachment to a task. Files
     * live standalone on the task; group them into a [TaskResponseDto] by
     * passing the returned ids to [createResponse] while task is IN_PROGRESS.
     */
    @Multipart
    @POST("tasks/{id}/files")
    suspend fun uploadFile(
        @Path("id") id: String,
        @Part file: MultipartBody.Part,
    ): TaskFileDto

    /**
     * projects-3dz9 — stream attachment bytes off the heap. Backend
     * (`backend/app/domains/tasks/api.py: download_task_file`, projects-4q04)
     * routes through Bearer auth; the response is the raw blob with
     * Content-Disposition holding the original filename. Pair with
     * `TaskRepository.downloadAttachment` which copies into cacheDir for
     * FileProvider sharing.
     */
    @Streaming
    @GET("tasks/{id}/files/{fileId}")
    suspend fun downloadFile(
        @Path("id") id: String,
        @Path("fileId") fileId: String,
    ): ResponseBody

    /**
     * projects-q7t9.1 — executor's work submission. Backend gates this to
     * `task.status === IN_PROGRESS` and to assignees of the task. Either
     * `comment` or `attachment_ids` (or both) must be present.
     */
    @POST("tasks/{id}/responses")
    suspend fun createResponse(
        @Path("id") id: String,
        @Body body: TaskResponseCreateBody,
    ): TaskResponseDto

    @GET("tasks/{id}/responses")
    suspend fun listResponses(@Path("id") id: String): List<TaskResponseDto>

    /**
     * samaradorlik-6fo.4 — reviewer manual re-run of the Gemini relevance
     * analysis. Resets the verdict to pending, re-enqueues the worker.
     */
    @POST("tasks/{id}/responses/{responseId}/reanalyze")
    suspend fun reanalyzeResponse(
        @Path("id") id: String,
        @Path("responseId") responseId: String,
    ): TaskResponseDto

    /**
     * projects-xehn — every TaskResponse from the descendant subtree of [id]
     * so the root creator reviews delegated work without drilling per
     * sub-task. Server gates this to the caller's creator chain (inclusive)
     * + SUPER_ADMIN; non-chain callers get HTTP 403.
     */
    @GET("tasks/{id}/descendant-responses")
    suspend fun listDescendantResponses(
        @Path("id") id: String,
    ): List<DescendantTaskResponseDto>

    /**
     * Create a task. Server enforces creator role + the urgent-deadline
     * window; client gates the same constraints earlier (see
     * `feature:tasks` validators) so users get inline errors before round
     * trips. Returns the freshly persisted task with assignees populated.
     */
    @POST("tasks")
    suspend fun create(@Body body: TaskCreateBody): TaskDto

    /**
     * projects-2jnn.5 — paginated comment thread on a task. Asc by
     * `created_at`. Backend gates to creator + assignees + super-admin.
     */
    @GET("tasks/{id}/comments")
    suspend fun listComments(
        @Path("id") id: String,
        @Query("page") page: Int = 1,
        @Query("page_size") pageSize: Int = 50,
    ): TaskCommentListDto

    /**
     * projects-2jnn.5 — append-only comment create. Backend fans out to the
     * per-task WS channel as `task.comment_created`.
     */
    @POST("tasks/{id}/comments")
    suspend fun createComment(
        @Path("id") id: String,
        @Body body: TaskCommentCreateBody,
    ): TaskCommentDto

    /**
     * samaradorlik-y03 — TASK_FLOW.md §8: an executor cannot reject a task
     * directly; they file a removal request for the creator to approve/reject.
     * Backend path is singular (`/removal-request`); the reason is ≥3 chars.
     * Mirrors web `tasksApi.createRemovalRequest`.
     */
    @POST("tasks/{id}/removal-request")
    suspend fun createRemovalRequest(
        @Path("id") id: String,
        @Body body: ExecutorRemovalRequestCreateBody,
    ): ExecutorRemovalRequestDto

    /**
     * samaradorlik-hpj — review wizard. The executor sizes the task, confirms
     * they saw the priority, and either acknowledges the deadline or asks for
     * a new one (which the backend routes into the deadline-request flow).
     * Assignee-only: 403 for anyone else, 400 on a closed task.
     * Mirrors `backend/app/domains/tasks/api.py::submit_task_review`.
     */
    @POST("tasks/{id}/review")
    suspend fun submitReview(
        @Path("id") id: String,
        @Body body: TaskReviewSubmitBody,
    ): TaskReviewDto

    /**
     * projects-rl1p — direct sub-tasks for a parent task. Mirrors
     * `GET /v1/tasks/{id}/children` on the backend and is used by the task
     * detail screen's "Sub-topshiriqlar" section.
     */
    @GET("tasks/{id}/children")
    suspend fun children(@Path("id") id: String): List<TaskChildDto>

    /**
     * projects-rl1p — root → parent → current breadcrumb chain. Empty for a
     * task with no parent (returns just itself).
     */
    @GET("tasks/{id}/ancestors")
    suspend fun ancestors(@Path("id") id: String): List<TaskAncestorDto>

    /**
     * projects-r4x6 — full descendant subtree (recursive). The flat task list
     * is scoped to direct creator/assignee involvement, so ancestors load this
     * to drill into sub-tasks delegated further down the chain. Returned flat
     * with `parent_task_id` so the client rebuilds the tree.
     */
    @GET("tasks/{id}/descendants")
    suspend fun descendants(@Path("id") id: String): List<TaskDescendantDto>

    // --- Core web-parity surface (samaradorlik mobile-parity) ---
    // The above covers read + status/comment/response mutations; the block
    // below brings mobile up to the web client's task workflow: task edit,
    // approval chain, cancel, attachment list/delete, comment edit/delete,
    // per-assignee status, blockers, and deadline requests. Paths mirror
    // `backend/app/domains/{tasks,blockers,deadline_requests}/api.py`.

    /**
     * Edit task fields (title/description/deadline/priority/tags/
     * overdue_reason). Server gates deadline edits on the DELAYED flag and
     * echoes the persisted task. Mirrors `PATCH /v1/tasks/{id}`.
     */
    @PATCH("tasks/{id}")
    suspend fun update(
        @Path("id") id: String,
        @Body body: TaskUpdateBody,
    ): TaskDto

    /**
     * Replace the assignee list wholesale. Server recomputes workload
     * warnings + re-validates the task-flow policy. Mirrors
     * `PATCH /v1/tasks/{id}/assignees`.
     */
    @PATCH("tasks/{id}/assignees")
    suspend fun updateAssignees(
        @Path("id") id: String,
        @Body body: AssigneesUpdateBody,
    ): TaskDto

    /**
     * Executor self-updates their per-executor state (ASSIGNED →
     * IN_PROGRESS → COMPLETED). Server recomputes the task's BLOCKED flag.
     * Mirrors `POST /v1/tasks/{id}/assignees/{userId}/status`.
     */
    @POST("tasks/{id}/assignees/{userId}/status")
    suspend fun updateAssigneeStatus(
        @Path("id") id: String,
        @Path("userId") userId: String,
        @Body body: AssigneeStatusUpdateBody,
    ): TaskDto

    /**
     * Cancel a task (Rahbar / Bo'lim boshlig'i). Terminal state that
     * cascades to non-terminal descendants. Preview the cascade first with
     * [cancelCascadePreview]. Mirrors `POST /v1/tasks/{id}/cancel`.
     */
    @POST("tasks/{id}/cancel")
    suspend fun cancel(
        @Path("id") id: String,
        @Body body: TaskCancelBody,
    ): TaskDto

    @GET("tasks/{id}/cascade-preview")
    suspend fun cancelCascadePreview(
        @Path("id") id: String,
    ): List<TaskCascadePreviewDto>

    // --- Approval chain (projects-l350) ---

    @GET("tasks/{id}/approvals")
    suspend fun listApprovals(@Path("id") id: String): List<TaskApprovalDto>

    /**
     * Record an APPROVED decision at the caller's pending level. When the
     * chain completes the server auto-transitions the task to COMPLETED.
     * Mirrors `POST /v1/tasks/{id}/approve`.
     */
    @POST("tasks/{id}/approve")
    suspend fun approve(
        @Path("id") id: String,
        @Body body: TaskApprovalActionBody,
    ): TaskApprovalDto

    /**
     * Record a REJECTED decision; reverts the task to IN_PROGRESS and marks
     * lower pending rows stale. `reason` required. Mirrors
     * `POST /v1/tasks/{id}/reject`.
     */
    @POST("tasks/{id}/reject")
    suspend fun reject(
        @Path("id") id: String,
        @Body body: TaskApprovalActionBody,
    ): TaskApprovalDto

    // --- Attachment list / delete (upload + download already above) ---

    @GET("tasks/{id}/files")
    suspend fun listFiles(@Path("id") id: String): List<TaskFileDto>

    @DELETE("tasks/{id}/files/{fileId}")
    suspend fun deleteFile(
        @Path("id") id: String,
        @Path("fileId") fileId: String,
    )

    // --- Comment edit / delete (5-minute author window, projects-2jnn.5) ---

    /**
     * Edit own comment inside the 5-minute window. Server returns HTTP 410
     * once the window has closed. Mirrors
     * `PATCH /v1/tasks/{id}/comments/{commentId}`.
     */
    @PATCH("tasks/{id}/comments/{commentId}")
    suspend fun updateComment(
        @Path("id") id: String,
        @Path("commentId") commentId: String,
        @Body body: TaskCommentUpdateBody,
    ): TaskCommentDto

    @DELETE("tasks/{id}/comments/{commentId}")
    suspend fun deleteComment(
        @Path("id") id: String,
        @Path("commentId") commentId: String,
    )

    // --- Blockers (backend/app/domains/blockers/api.py) ---

    /**
     * Raise a blocker on a task. When `pause_deadline` is true the server
     * sets the BLOCKED flag and pauses the deadline clock. Mirrors
     * `POST /v1/blockers`.
     */
    @POST("blockers")
    suspend fun createBlocker(@Body body: BlockerCreateBody): BlockerDto

    /**
     * Resolve a blocker (Rahbar / Bo'lim boshlig'i / SUPER_ADMIN). Clears
     * BLOCKED once no other pausing blocker remains. Mirrors
     * `POST /v1/blockers/{id}/resolve`.
     */
    @POST("blockers/{id}/resolve")
    suspend fun resolveBlocker(@Path("id") id: String): BlockerDto

    // --- Deadline requests (backend/app/domains/deadline_requests/api.py) ---

    /**
     * Executor proposes a new deadline. Server allows one PENDING request
     * per task and stamps `Task.proposed_deadline`. Mirrors
     * `POST /v1/tasks/{id}/deadline-request`.
     */
    @POST("tasks/{id}/deadline-request")
    suspend fun createDeadlineRequest(
        @Path("id") id: String,
        @Body body: DeadlineRequestCreateBody,
    ): DeadlineRequestDto

    @GET("deadline-requests")
    suspend fun listDeadlineRequests(
        @Query("status") status: String? = null,
        @Query("task_id") taskId: String? = null,
    ): List<DeadlineRequestDto>

    @GET("deadline-requests/{id}")
    suspend fun getDeadlineRequest(@Path("id") id: String): DeadlineRequestDto

    @POST("deadline-requests/{id}/approve")
    suspend fun approveDeadlineRequest(
        @Path("id") id: String,
        @Body body: DeadlineRequestDecisionBody,
    ): DeadlineRequestDto

    @POST("deadline-requests/{id}/reject")
    suspend fun rejectDeadlineRequest(
        @Path("id") id: String,
        @Body body: DeadlineRequestDecisionBody,
    ): DeadlineRequestDto

    companion object {
        const val DEFAULT_PAGE_SIZE: Int = 100
    }
}

/**
 * Wire shape for `GET /v1/tasks`. Server-side pagination envelope —
 * matches `NotificationListDto`. The list screen consumes [items] and
 * ignores the page metadata for now (P4.x stays single-page; pagination
 * lands later). Defaulted fields keep us forward-compatible with servers
 * that may rename or drop counters.
 */
@Serializable
data class TaskListDto(
    val items: List<TaskDto> = emptyList(),
    val total: Int = 0,
    val page: Int = 1,
    @SerialName("page_size") val pageSize: Int = 0,
)

@Serializable
data class TaskStatusUpdateBody(
    val status: String,
    @SerialName("overdue_reason") val overdueReason: String? = null,
)

/**
 * projects-q7t9.1 — wire shape for `POST /tasks/{id}/files` and the listing
 * endpoint. Only the fields the platform consumes are decoded; presigned
 * URLs come from a separate endpoint and are not modeled here yet. Standalone
 * uploads carry `responseId == null`; uploads grouped into a TaskResponse
 * share that response's id.
 */
@Serializable
data class TaskFileDto(
    val id: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("user_id") val userId: String,
    val filename: String,
    @SerialName("size_bytes") val sizeBytes: Long,
    @SerialName("content_type") val contentType: String? = null,
    @SerialName("response_id") val responseId: String? = null,
    @SerialName("created_at") val createdAt: String,
)

/**
 * projects-q7t9.1 — executor work submission. Server requires either a
 * non-empty `comment` or at least one entry in `attachment_ids` (which must
 * already belong to the task via prior `uploadFile` calls).
 */
@Serializable
data class TaskResponseCreateBody(
    val comment: String? = null,
    @SerialName("attachment_ids") val attachmentIds: List<String> = emptyList(),
)

/**
 * projects-3f0g — embedded {id, full_name} so descendant-response consumers
 * can render the author without joining the root task's assignees (which
 * don't include sub-task executors). `authorId` kept for compatibility.
 */
@Serializable
data class AuthorRefDto(
    val id: String,
    @SerialName("full_name") val fullName: String,
)

@Serializable
data class TaskResponseDto(
    val id: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("author_id") val authorId: String,
    // Default keeps test fixtures and any pre-3f0g cached payload deserializing.
    // Backend (post-3f0g) always sends a populated value.
    val author: AuthorRefDto = AuthorRefDto(id = "", fullName = ""),
    val comment: String? = null,
    @SerialName("created_at") val createdAt: String,
    val files: List<TaskFileDto> = emptyList(),
    // samaradorlik-6fo: async Gemini relevance analysis (may still be pending).
    @SerialName("relevance_score") val relevanceScore: Int? = null,
    @SerialName("relevance_verdict") val relevanceVerdict: String? = null,
    @SerialName("relevance_reasoning") val relevanceReasoning: String? = null,
    @SerialName("relevance_status") val relevanceStatus: String = "pending",
    @SerialName("analyzed_at") val analyzedAt: String? = null,
)

/**
 * projects-xehn — wire shape for `GET /tasks/{id}/descendant-responses`.
 * Same fields as [TaskResponseDto] plus the originating sub-task's identity
 * + depth (1 = direct child) so the root view can group without an extra
 * metadata round-trip.
 */
@Serializable
data class DescendantTaskResponseDto(
    val id: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("author_id") val authorId: String,
    val author: AuthorRefDto = AuthorRefDto(id = "", fullName = ""),
    val comment: String? = null,
    @SerialName("created_at") val createdAt: String,
    val files: List<TaskFileDto> = emptyList(),
    // samaradorlik-6fo: relevance analysis parity with TaskResponseDto.
    @SerialName("relevance_score") val relevanceScore: Int? = null,
    @SerialName("relevance_verdict") val relevanceVerdict: String? = null,
    @SerialName("relevance_reasoning") val relevanceReasoning: String? = null,
    @SerialName("relevance_status") val relevanceStatus: String = "pending",
    @SerialName("analyzed_at") val analyzedAt: String? = null,
    @SerialName("sub_task") val subTask: SubTaskRefDto,
)

@Serializable
data class SubTaskRefDto(
    val id: String,
    val title: String,
    val depth: Int,
)

/**
 * Wire shape for `POST /tasks`. Mirrors backend `TaskCreate` in
 * `backend/app/domains/tasks/schemas.py`. Optional fields are omitted with
 * `null` so the server applies its own defaults (e.g. business-day deadline,
 * single-assignee responsibility, empty tag list).
 */
@Serializable
data class TaskCreateBody(
    val title: String,
    val description: String? = null,
    val type: String = "simple",
    val priority: String = "medium",
    @SerialName("assignee_ids") val assigneeIds: List<String>,
    @SerialName("responsible_assignee_id") val responsibleAssigneeId: String? = null,
    @SerialName("department_id") val departmentId: String? = null,
    val deadline: String? = null,
    val tags: List<String> = emptyList(),
    /**
     * projects-rl1p: when set, this task is a sub-task. Backend validates
     * that the caller is on the parent's assignee list and that the deadline
     * fits inside the parent window.
     */
    @SerialName("parent_task_id") val parentTaskId: String? = null,
)

@Serializable
data class TaskDto(
    val id: String,
    val title: String,
    val description: String? = null,
    val type: String,
    val priority: String,
    val status: String,
    @SerialName("creator_id") val creatorId: String,
    @SerialName("department_id") val departmentId: String? = null,
    val deadline: String? = null,
    val tags: List<String> = emptyList(),
    @SerialName("total_paused_minutes") val totalPausedMinutes: Int = 0,
    @SerialName("overdue_reason") val overdueReason: String? = null,
    @SerialName("completed_at") val completedAt: String? = null,
    /**
     * samaradorlik-a4g: cancellation metadata surfaced from TaskOut so the
     * detail screen can render the reason card + "Bekor qilindi" footer line,
     * matching the web TaskDrawer. Both null unless status == cancelled.
     */
    @SerialName("cancelled_at") val cancelledAt: String? = null,
    @SerialName("cancellation_reason") val cancellationReason: String? = null,
    @SerialName("created_at") val createdAt: String,
    @SerialName("updated_at") val updatedAt: String,
    @SerialName("active_blocker_count") val activeBlockerCount: Int = 0,
    /** TASK_FLOW.md §2.2 sub-state flags surfaced from `task_flags` (resolved_at IS NULL). */
    @SerialName("active_flags") val activeFlags: List<String> = emptyList(),
    val assignees: List<TaskAssigneeDto> = emptyList(),
    /**
     * projects-rl1p: hierarchical creator-chain. NULL → this task is a root.
     */
    @SerialName("parent_task_id") val parentTaskId: String? = null,
    /**
     * projects-l350: latest REJECTED approval surfaced on the task — persists
     * after the task drops back to IN_PROGRESS so creator + every assignee in
     * the chain can read the rejector's reason without polling /approvals.
     */
    @SerialName("last_rejection") val lastRejection: LastRejectionDto? = null,
    /**
     * projects-raq5: comment thread counters. `lastCommentAt` is null when the
     * task has no comments. Unread is computed client-side by comparing
     * against a locally-stored last-seen-at — backend has no read tracking.
     */
    @SerialName("comment_count") val commentCount: Int = 0,
    @SerialName("last_comment_at") val lastCommentAt: String? = null,
)


/**
 * projects-l350 — latest REJECTED approval row. Surfaced on TaskDto so the
 * detail screen renders the rejection banner without an extra round-trip.
 */
@Serializable
data class LastRejectionDto(
    @SerialName("approver_id") val approverId: String,
    val level: Int,
    val round: Int,
    val reason: String? = null,
    @SerialName("decided_at") val decidedAt: String? = null,
)


/**
 * Direct sub-task projection — projects-rl1p. Light shape so the tree view
 * doesn't pay for the full TaskDto for each child.
 */
@Serializable
data class TaskChildDto(
    val id: String,
    val title: String,
    val status: String,
    @SerialName("creator_id") val creatorId: String,
    val deadline: String? = null,
    @SerialName("assignee_ids") val assigneeIds: List<String> = emptyList(),
)


/**
 * One ancestor entry in the breadcrumb chain — projects-rl1p.
 */
@Serializable
data class TaskAncestorDto(
    val id: String,
    val title: String,
    val status: String,
    @SerialName("creator_id") val creatorId: String,
    val deadline: String? = null,
)


/**
 * Recursive descendant projection — projects-r4x6. Returned flat with
 * `parentTaskId` so the client reassembles the subtree for hierarchy
 * drill-down.
 */
@Serializable
data class TaskDescendantDto(
    val id: String,
    val title: String,
    val status: String,
    @SerialName("creator_id") val creatorId: String,
    @SerialName("parent_task_id") val parentTaskId: String? = null,
    val deadline: String? = null,
    @SerialName("assignee_ids") val assigneeIds: List<String> = emptyList(),
)

/**
 * projects-2jnn.5 — wire shape for `POST /tasks/{id}/comments`. Server caps
 * length at 4000; client mirrors the gate before round-trip.
 */
@Serializable
data class TaskCommentCreateBody(
    val content: String,
)

/**
 * samaradorlik-y03 — request body for POST /tasks/{id}/removal-request.
 * `reason` is the executor's ≥3-char justification (backend enforces
 * min_length=3). Mirrors ExecutorRemovalRequestCreate on the backend.
 */
@Serializable
data class ExecutorRemovalRequestCreateBody(
    val reason: String,
)

/**
 * samaradorlik-y03 — the created removal-request row (backend
 * ExecutorRemovalRequestOut). Only the fields the mobile UI needs to confirm
 * the request landed are modelled; extra wire fields are ignored.
 */
@Serializable
data class ExecutorRemovalRequestDto(
    val id: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("executor_id") val executorId: String,
    val reason: String,
    val status: String,
    @SerialName("created_at") val createdAt: String,
)

/**
 * projects-2jnn.5 — single comment row. `author` is the embedded {id,
 * full_name} so the UI renders without joining the assignee list (commenter
 * may be the creator who isn't an assignee).
 */
@Serializable
data class TaskCommentDto(
    val id: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("user_id") val userId: String,
    val author: AuthorRefDto = AuthorRefDto(id = "", fullName = ""),
    val content: String,
    @SerialName("created_at") val createdAt: String,
)

/**
 * projects-2jnn.5 — paginated envelope for `GET /tasks/{id}/comments`.
 * Mirrors `TaskCommentListOut` in `backend/app/domains/tasks/schemas.py`.
 */
@Serializable
data class TaskCommentListDto(
    val total: Int = 0,
    val page: Int = 1,
    @SerialName("page_size") val pageSize: Int = 0,
    val data: List<TaskCommentDto> = emptyList(),
)

@Serializable
data class TaskAssigneeDto(
    @SerialName("user_id") val userId: String,
    @SerialName("full_name") val fullName: String,
    val email: String,
    @SerialName("is_responsible") val isResponsible: Boolean = false,
    val status: String,
    @SerialName("completed_at") val completedAt: String? = null,
    @SerialName("notification_outcome") val notificationOutcome: String? = null,
    @SerialName("notification_at") val notificationAt: String? = null,
    @SerialName("notification_skip_reason") val notificationSkipReason: String? = null,
    // samaradorlik-hpj — review-wizard state. `reviewedAt == null` means the
    // executor still owes an estimate, which is what gates the wizard CTA.
    @SerialName("effort_estimate") val effortEstimate: String? = null,
    @SerialName("reviewed_at") val reviewedAt: String? = null,
    @SerialName("priority_ack") val priorityAck: Boolean = false,
    @SerialName("deadline_ack") val deadlineAck: Boolean = false,
)

/**
 * samaradorlik-hpj — body for `POST /tasks/{id}/review`.
 *
 * `estimate` carries the [EffortRange] wire literal (e.g. `"2-3 days"`), kept
 * as a String per the house rule that DTOs never hold enums. `explicitNulls =
 * false` in NetworkJson drops the two optional deadline fields when unset,
 * which is exactly what the server's validator expects. Requesting a change
 * and acknowledging the deadline are mutually exclusive server-side.
 */
@Serializable
data class TaskReviewSubmitBody(
    val estimate: String,
    @SerialName("priority_ack") val priorityAck: Boolean = false,
    @SerialName("deadline_ack") val deadlineAck: Boolean = false,
    @SerialName("requested_deadline") val requestedDeadline: String? = null,
    @SerialName("deadline_reason") val deadlineReason: String? = null,
)

/** samaradorlik-hpj — response of `POST /tasks/{id}/review`. */
@Serializable
data class TaskReviewDto(
    @SerialName("task_id") val taskId: String,
    @SerialName("user_id") val userId: String,
    @SerialName("effort_estimate") val effortEstimate: String,
    @SerialName("reviewed_at") val reviewedAt: String,
    @SerialName("priority_ack") val priorityAck: Boolean = false,
    @SerialName("deadline_ack") val deadlineAck: Boolean = false,
    @SerialName("deadline_request_id") val deadlineRequestId: String? = null,
    // True when the estimate cannot fit the time left — the UI should warn
    // rather than silently dismissing the wizard.
    @SerialName("estimate_exceeds_deadline") val estimateExceedsDeadline: Boolean = false,
)

// --- Core web-parity wire shapes ---

/**
 * Wire shape for `PATCH /tasks/{id}`. Every field is optional — only the
 * ones sent are updated. `null` omits the field so the server leaves it
 * untouched (contrast with clearing, which the backend doesn't model here).
 */
@Serializable
data class TaskUpdateBody(
    val title: String? = null,
    val description: String? = null,
    val deadline: String? = null,
    val priority: String? = null,
    val tags: List<String>? = null,
    @SerialName("overdue_reason") val overdueReason: String? = null,
    @SerialName("proposed_deadline") val proposedDeadline: String? = null,
)

/** Wire shape for `PATCH /tasks/{id}/assignees`. */
@Serializable
data class AssigneesUpdateBody(
    @SerialName("assignee_ids") val assigneeIds: List<String>,
    @SerialName("responsible_assignee_id") val responsibleAssigneeId: String? = null,
)

/** Wire shape for `POST /tasks/{id}/assignees/{userId}/status`. */
@Serializable
data class AssigneeStatusUpdateBody(
    val status: String,
)

/** Wire shape for `POST /tasks/{id}/cancel`. */
@Serializable
data class TaskCancelBody(
    val reason: String? = null,
)

/** One descendant that auto-cancels — `GET /tasks/{id}/cascade-preview`. */
@Serializable
data class TaskCascadePreviewDto(
    val id: String,
    val title: String,
    val status: String,
    @SerialName("parent_task_id") val parentTaskId: String? = null,
)

/**
 * One approval-chain row — `GET /tasks/{id}/approvals`. Shape mirrors the
 * backend `TaskApprovalOut`: no `task_id`, `approver_id` + `decision` always
 * present. `reason`/`decided_at` are null until the approver acts.
 */
@Serializable
data class TaskApprovalDto(
    val id: String,
    @SerialName("approver_id") val approverId: String,
    /** Backend-resolved approver display name (null when the user row is gone). */
    @SerialName("approver_name") val approverName: String? = null,
    val level: Int,
    val round: Int = 1,
    val decision: String? = null,
    val reason: String? = null,
    @SerialName("decided_at") val decidedAt: String? = null,
)

/** Wire shape for `POST /tasks/{id}/{approve,reject}`. */
@Serializable
data class TaskApprovalActionBody(
    val reason: String? = null,
)

/** Wire shape for `PATCH /tasks/{id}/comments/{commentId}`. */
@Serializable
data class TaskCommentUpdateBody(
    val content: String,
)

/** Wire shape for `POST /blockers`. */
@Serializable
data class BlockerCreateBody(
    val type: String,
    val description: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("pause_deadline") val pauseDeadline: Boolean = false,
)

/** One blocker row — response of `POST /blockers` and `/blockers/{id}/resolve`. */
@Serializable
data class BlockerDto(
    val id: String,
    @SerialName("task_id") val taskId: String,
    val type: String,
    val description: String,
    val status: String,
    @SerialName("pause_deadline") val pauseDeadline: Boolean = false,
    @SerialName("created_at") val createdAt: String,
    @SerialName("resolved_at") val resolvedAt: String? = null,
)

/** Wire shape for `POST /tasks/{id}/deadline-request`. */
@Serializable
data class DeadlineRequestCreateBody(
    @SerialName("new_deadline") val newDeadline: String,
    val reason: String,
)

/** Wire shape for `POST /deadline-requests/{id}/{approve,reject}`. */
@Serializable
data class DeadlineRequestDecisionBody(
    @SerialName("decision_reason") val decisionReason: String? = null,
)

/** One deadline request — `GET /deadline-requests` + create/decision responses. */
@Serializable
data class DeadlineRequestDto(
    val id: String,
    @SerialName("task_id") val taskId: String,
    @SerialName("requester_id") val requesterId: String,
    @SerialName("new_deadline") val newDeadline: String,
    val reason: String,
    val status: String,
    @SerialName("decision_reason") val decisionReason: String? = null,
    @SerialName("decided_by") val decidedBy: String? = null,
    @SerialName("created_at") val createdAt: String,
    @SerialName("decided_at") val decidedAt: String? = null,
)
