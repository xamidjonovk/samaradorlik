package uz.hokimiyat.core.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import okhttp3.MultipartBody
import okhttp3.ResponseBody
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Multipart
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
)
