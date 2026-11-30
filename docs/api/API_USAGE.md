# API foydalanish hisoboti

Generatsiya: `python3 scripts/gen_api_docs.py`. Swagger: `docs/api/swagger.html`.

**291 / 378** REST endpoint web frontendda ishlatiladi. WebSocket: 2 kanal.

## Sahifa → endpointlar

### `/ (layout: frontend/src/app/(app)/layout.tsx)`

- GET /v1/assistant/draft-pending-count
- GET /v1/majlis/today-count
- GET /v1/me/permissions
- GET /v1/notifications
- GET /v1/tasks/overdue-count
- GET /v1/users/me
- POST /v1/auth/impersonate
- POST /v1/auth/impersonate/stop
- POST /v1/auth/refresh
- POST /v1/notifications/read-all
- POST /v1/notifications/{notification_id}/read
- WS event assistant.draft.changed
- WS event assistant.draft.created
- WS event assistant.draft.routed
- WS event majlis.cancelled
- WS event majlis.created
- WS event majlis.updated
- WS event task.cancelled
- WS event task.created
- WS event task.deadline_changed
- WS event task.status_changed
- WS event task.updated

### `/ (layout: frontend/src/app/layout.tsx)`

- POST /v1/auth/refresh
- POST /v1/telegram/miniapp/auth
- WS /ws/{user_id}
- WS event blocker.created
- WS event blocker.resolved
- WS event task.approval_completed
- WS event task.approval_decided
- WS event task.approval_pending
- WS event task.cancelled
- WS event task.created
- WS event task.escalated
- WS event task.executor_removal_decided
- WS event task.executor_removal_requested
- WS event task.flag_cleared
- WS event task.flag_set
- WS event task.status_changed

### `/admin/assignment-locks`

- GET /v1/me/permissions
- GET /v1/users
- POST /v1/admin/users/{user_id}/unlock-assignments
- POST /v1/auth/refresh

### `/admin/audit`

- GET /v1/audit

### `/admin/calendar`

- DELETE /v1/admin/departments/{department_id}/holidays/{holiday_date}
- DELETE /v1/admin/departments/{department_id}/work-config
- GET /v1/admin/departments/{department_id}/holidays
- GET /v1/admin/departments/{department_id}/work-config
- GET /v1/admin/holidays
- GET /v1/calendar/work-config
- GET /v1/departments
- GET /v1/departments/tree
- GET /v1/me/permissions
- POST /v1/admin/departments/{department_id}/holidays
- POST /v1/auth/refresh
- PUT /v1/admin/departments/{department_id}/work-config

### `/admin/departments`

- DELETE /v1/departments/{dept_id}
- GET /v1/departments/tree
- GET /v1/me/permissions
- PATCH /v1/departments/{dept_id}
- POST /v1/auth/refresh
- POST /v1/departments

### `/admin/manual-fcm-users`

- GET /v1/users
- PATCH /v1/users/{user_id}/manual-fcm-permission

### `/admin/notification-log`

- GET /v1/notifications/admin/log

### `/admin/notification-monitoring`

- GET /v1/admin/notification-sends
- GET /v1/admin/notification-sends/metrics

### `/admin/notifications`

- GET /v1/admin/notification-policies
- PUT /v1/admin/notification-policies/{event_type}

### `/admin/permissions`

- GET /v1/admin/permissions
- GET /v1/admin/permissions/departments/{department_id}
- GET /v1/admin/permissions/roles
- GET /v1/admin/permissions/users/{user_id}
- GET /v1/departments
- GET /v1/me/permissions
- GET /v1/users
- POST /v1/auth/refresh
- PUT /v1/admin/permissions/departments/{department_id}
- PUT /v1/admin/permissions/roles/{role}
- PUT /v1/admin/permissions/users/{user_id}

### `/admin/recording-monitor`

- GET /v1/audio/sessions/admin/active
- POST /v1/auth/refresh

### `/admin/recurrences`

- DELETE /v1/recurrences/{rec_id}
- GET /v1/recurrences
- PATCH /v1/recurrences/{rec_id}

### `/admin/removal-requests`

- GET /v1/me/permissions
- GET /v1/removal-requests
- GET /v1/tasks/{task_id}
- GET /v1/users
- POST /v1/auth/refresh
- POST /v1/removal-requests/{request_id}/approve
- POST /v1/removal-requests/{request_id}/reject

### `/admin/task-flow`

- DELETE /v1/task-flow/rules/{rule_id}
- GET /v1/departments
- GET /v1/me/permissions
- GET /v1/task-flow/rules
- POST /v1/auth/refresh
- POST /v1/task-flow/rules
- PUT /v1/task-flow/rules/{rule_id}

### `/admin/task-history-grants`

- DELETE /v1/admin/task-history-grants/{grant_id}
- GET /v1/admin/task-history-grants
- GET /v1/users
- POST /v1/admin/task-history-grants

### `/admin/task-sources`

- DELETE /v1/task-sources/{source_id}
- GET /v1/me/permissions
- GET /v1/task-sources
- PATCH /v1/task-sources/{source_id}
- POST /v1/auth/refresh
- POST /v1/task-sources
- PUT /v1/task-sources/reorder

### `/admin/token-policy`

- GET /v1/admin/token-policy
- GET /v1/me/permissions
- POST /v1/auth/refresh
- PUT /v1/admin/token-policy

### `/admin/users`

- DELETE /v1/users/{user_id}
- DELETE /v1/users/{user_id}/avatar
- GET /v1/departments/tree
- GET /v1/users
- PATCH /v1/users/{user_id}
- PATCH /v1/users/{user_id}/active
- POST /v1/auth/impersonate
- POST /v1/auth/impersonate/stop
- POST /v1/auth/refresh
- POST /v1/users
- POST /v1/users/{user_id}/avatar
- POST /v1/users/{user_id}/reset-password

### `/ai-hokimlik`

- DELETE /v1/ai-command-center/cases/{case_id}
- GET /v1/ai-command-center/cases
- GET /v1/ai-command-center/cases/{case_id}
- GET /v1/ai-command-center/cases/{case_id}/claims
- GET /v1/ai-command-center/cases/{case_id}/evidence
- GET /v1/ai-command-center/cases/{case_id}/messages
- GET /v1/ai-command-center/council-runs/{run_id}
- GET /v1/users
- PATCH /v1/ai-command-center/cases/{case_id}
- POST /v1/ai-command-center/cases
- POST /v1/ai-command-center/cases/{case_id}/council-runs
- POST /v1/ai-command-center/cases/{case_id}/evidence
- POST /v1/ai-command-center/cases/{case_id}/evidence/file
- POST /v1/ai-command-center/cases/{case_id}/forward
- POST /v1/ai-command-center/cases/{case_id}/messages
- POST /v1/ai-command-center/cases/{case_id}/scenarios/compare
- POST /v1/auth/refresh

### `/ai-hokimlik/javob/[actionId]`

- GET /v1/ai-command-replies/{action_id}
- POST /v1/ai-command-replies/{action_id}

### `/calendar`

- DELETE /v1/admin/holidays/{holiday_id}
- GET /v1/calendar/holidays
- GET /v1/calendar/work-config
- GET /v1/majlis/month
- GET /v1/tasks
- POST /v1/admin/holidays
- POST /v1/auth/refresh
- PUT /v1/admin/system-config

### `/change-password`

- POST /v1/auth/change-password
- POST /v1/auth/refresh

### `/dashboard`

- GET /v1/calendar/overlap
- GET /v1/dashboard-files/ticket-categories
- GET /v1/departments
- GET /v1/majlis/mine
- GET /v1/me/permissions
- GET /v1/problems/leader/inbox
- GET /v1/region/meta
- GET /v1/region/narx/overview
- GET /v1/region/overview/{tid}
- GET /v1/region/rank
- GET /v1/region/series
- GET /v1/staff/inactive-logins
- GET /v1/staff/summary
- GET /v1/task-flow/assignable-users
- GET /v1/task-sources
- GET /v1/tasks
- GET /v1/tasks/source-stats
- GET /v1/tasks/workload-check
- GET /v1/users/leaderboard
- GET /v1/users/me
- GET /v1/voice/status
- POST /v1/assistant/submissions
- POST /v1/auth/refresh
- POST /v1/notifications/manual-send
- POST /v1/tasks
- POST /v1/tasks/form-fields/upload-sample
- POST /v1/tasks/quick-voice
- POST /v1/tasks/voice-draft
- POST /v1/voice/ask
- POST /v1/voice/ask-text

### `/dashboard-files`

- DELETE /v1/dashboard-files/items/{item_id}
- GET /v1/dashboard-files/items/mine
- GET /v1/dashboard-files/items/{item_id}/grid
- GET /v1/dashboard-files/items/{item_id}/template
- GET /v1/dashboard-files/submissions/{submission_id}/file
- GET /v1/dashboard-files/ticket-categories
- PATCH /v1/dashboard-files/submissions/{submission_id}
- PATCH /v1/dashboard-files/submissions/{submission_id}/dashboard
- POST /v1/auth/refresh
- POST /v1/dashboard-files/items/{item_id}/submissions
- POST /v1/dashboard-files/submissions/{submission_id}/approve

### `/dashboard-files/manage`

- DELETE /v1/dashboard-files/items/{item_id}
- GET /v1/dashboard-files/categories
- GET /v1/dashboard-files/items
- GET /v1/dashboard-files/items/{item_id}/grid
- GET /v1/me/permissions
- GET /v1/users
- PATCH /v1/dashboard-files/items/{item_id}
- POST /v1/auth/refresh
- POST /v1/dashboard-files/categories
- POST /v1/dashboard-files/grid-preview
- POST /v1/dashboard-files/items
- POST /v1/dashboard-files/items/{item_id}/confirm

### `/dashboard-files/self`

- GET /v1/dashboard-files/categories
- GET /v1/dashboard-files/items/{item_id}/grid
- PATCH /v1/dashboard-files/submissions/{submission_id}/dashboard
- POST /v1/dashboard-files/categories
- POST /v1/dashboard-files/items/self
- POST /v1/dashboard-files/submissions/{submission_id}/approve

### `/dashboard-summaries/[categoryId]`

- GET /v1/dashboard-files/items/{item_id}/grid
- GET /v1/dashboard-files/submissions/{submission_id}/file
- GET /v1/dashboard-files/ticket-categories
- GET /v1/dashboard-files/tickets
- GET /v1/me/permissions
- PATCH /v1/dashboard-files/submissions/{submission_id}/dashboard
- POST /v1/auth/refresh
- POST /v1/dashboard-files/tickets/reorder

### `/dashboard/task-sources/[id]`

- DELETE /v1/tasks/{task_id}
- DELETE /v1/tasks/{task_id}/comments/{comment_id}
- DELETE /v1/tasks/{task_id}/files/{file_id}
- DELETE /v1/tasks/{task_id}/history/grants/{grant_id}
- GET /v1/calendar/holidays
- GET /v1/calendar/overlap
- GET /v1/calendar/work-config
- GET /v1/departments
- GET /v1/task-flow/assignable-users
- GET /v1/task-sources
- GET /v1/tasks
- GET /v1/tasks/form-fields/download-sample
- GET /v1/tasks/workload-check
- GET /v1/tasks/{task_id}
- GET /v1/tasks/{task_id}/ancestors
- GET /v1/tasks/{task_id}/approvals
- GET /v1/tasks/{task_id}/cascade-preview
- GET /v1/tasks/{task_id}/comments
- GET /v1/tasks/{task_id}/descendant-responses
- GET /v1/tasks/{task_id}/descendants
- GET /v1/tasks/{task_id}/files
- GET /v1/tasks/{task_id}/files/{file_id}
- GET /v1/tasks/{task_id}/history
- GET /v1/tasks/{task_id}/history/can-view
- GET /v1/tasks/{task_id}/history/grants
- GET /v1/tasks/{task_id}/responses
- GET /v1/users
- PATCH /v1/tasks/{task_id}
- PATCH /v1/tasks/{task_id}/assignees
- PATCH /v1/tasks/{task_id}/comments/{comment_id}
- PATCH /v1/tasks/{task_id}/supervisors
- POST /v1/auth/refresh
- POST /v1/tasks
- POST /v1/tasks/form-fields/upload-sample
- POST /v1/tasks/{task_id}/approve
- POST /v1/tasks/{task_id}/assignees/{user_id}/status
- POST /v1/tasks/{task_id}/cancel
- POST /v1/tasks/{task_id}/comments
- POST /v1/tasks/{task_id}/files
- POST /v1/tasks/{task_id}/history/grants
- POST /v1/tasks/{task_id}/reject
- POST /v1/tasks/{task_id}/responses
- POST /v1/tasks/{task_id}/responses/{response_id}/reanalyze
- POST /v1/tasks/{task_id}/review
- POST /v1/tasks/{task_id}/status
- WS /ws/{user_id} (subscribe_task)
- WS event task.comment_created
- WS event task.comment_deleted
- WS event task.comment_updated

### `/initiatives`

- GET /v1/initiative/
- GET /v1/me/permissions
- PATCH /v1/initiative/{initiative_id}
- POST /v1/auth/refresh
- POST /v1/initiative/

### `/initiatives/[id]`

- DELETE /v1/initiative/{initiative_id}
- DELETE /v1/initiative/{initiative_id}/files/{file_id}
- GET /v1/departments
- GET /v1/initiative/{initiative_id}
- GET /v1/initiative/{initiative_id}/files/{file_id}
- GET /v1/me/permissions
- GET /v1/users
- PATCH /v1/initiative/{initiative_id}
- POST /v1/auth/refresh
- POST /v1/initiative/
- POST /v1/initiative/{initiative_id}/decide
- POST /v1/initiative/{initiative_id}/files
- POST /v1/initiative/{initiative_id}/share
- POST /v1/initiative/{initiative_id}/submit

### `/kanban`

- DELETE /v1/saved-views/{view_id}
- DELETE /v1/tasks/{task_id}/comments/{comment_id}
- DELETE /v1/tasks/{task_id}/files/{file_id}
- DELETE /v1/tasks/{task_id}/history/grants/{grant_id}
- GET /v1/calendar/holidays
- GET /v1/calendar/overlap
- GET /v1/calendar/work-config
- GET /v1/departments
- GET /v1/saved-views
- GET /v1/task-flow/assignable-users
- GET /v1/task-sources
- GET /v1/tasks
- GET /v1/tasks/form-fields/download-sample
- GET /v1/tasks/workload-check
- GET /v1/tasks/{task_id}
- GET /v1/tasks/{task_id}/ancestors
- GET /v1/tasks/{task_id}/approvals
- GET /v1/tasks/{task_id}/cascade-preview
- GET /v1/tasks/{task_id}/comments
- GET /v1/tasks/{task_id}/descendant-responses
- GET /v1/tasks/{task_id}/descendants
- GET /v1/tasks/{task_id}/files
- GET /v1/tasks/{task_id}/files/{file_id}
- GET /v1/tasks/{task_id}/history
- GET /v1/tasks/{task_id}/history/can-view
- GET /v1/tasks/{task_id}/history/grants
- GET /v1/tasks/{task_id}/responses
- GET /v1/users
- PATCH /v1/saved-views/{view_id}
- PATCH /v1/tasks/{task_id}
- PATCH /v1/tasks/{task_id}/assignees
- PATCH /v1/tasks/{task_id}/comments/{comment_id}
- PATCH /v1/tasks/{task_id}/supervisors
- POST /v1/auth/refresh
- POST /v1/saved-views
- POST /v1/tasks
- POST /v1/tasks/form-fields/upload-sample
- POST /v1/tasks/{task_id}/approve
- POST /v1/tasks/{task_id}/assignees/{user_id}/status
- POST /v1/tasks/{task_id}/cancel
- POST /v1/tasks/{task_id}/comments
- POST /v1/tasks/{task_id}/files
- POST /v1/tasks/{task_id}/history/grants
- POST /v1/tasks/{task_id}/reject
- POST /v1/tasks/{task_id}/responses
- POST /v1/tasks/{task_id}/responses/{response_id}/reanalyze
- POST /v1/tasks/{task_id}/review
- POST /v1/tasks/{task_id}/status
- WS /ws/{user_id} (subscribe_task)
- WS event task.comment_created
- WS event task.comment_deleted
- WS event task.comment_updated

### `/link-telegram`

- GET /v1/telegram/link/status
- POST /v1/auth/me/password
- POST /v1/auth/refresh
- POST /v1/telegram/link/init

### `/login`

- GET /v1/me/nav
- POST /v1/auth/login
- POST /v1/auth/refresh
- POST /v1/telegram/miniapp/auth

### `/majlis`

- GET /v1/departments
- GET /v1/majlis/day
- GET /v1/majlis/month
- GET /v1/majlis/{majlis_id}
- GET /v1/majlis/{majlis_id}/files/{file_id}
- GET /v1/task-flow/assignable-users
- GET /v1/users
- PATCH /v1/majlis/{majlis_id}
- POST /v1/auth/refresh
- POST /v1/majlis
- POST /v1/majlis/{majlis_id}/cancel
- WS event majlis.cancelled
- WS event majlis.created
- WS event majlis.updated

### `/majlis/meniki`

- GET /v1/majlis/mine
- GET /v1/majlis/{majlis_id}
- GET /v1/majlis/{majlis_id}/files/{file_id}
- POST /v1/auth/refresh
- POST /v1/majlis/{majlis_id}/cancel

### `/majlis/tarix`

- GET /v1/majlis/history
- GET /v1/majlis/{majlis_id}
- GET /v1/majlis/{majlis_id}/files/{file_id}
- POST /v1/auth/refresh
- POST /v1/majlis/{majlis_id}/cancel

### `/meetings`

- GET /v1/audio/analytics
- GET /v1/audio/candidates
- GET /v1/audio/sessions
- GET /v1/audio/sessions/{session_id}/utterances
- GET /v1/audio/templates
- GET /v1/users/search
- PATCH /v1/audio/sessions/{session_id}/end
- PATCH /v1/audio/sessions/{session_id}/template
- POST /v1/audio/candidates/{candidate_id}/approve
- POST /v1/audio/candidates/{candidate_id}/reject
- POST /v1/audio/sessions
- POST /v1/audio/sessions/document
- POST /v1/audio/sessions/{session_id}/chunks
- POST /v1/audio/sessions/{session_id}/retry-finalize
- POST /v1/auth/refresh
- WS /ws/meeting/{session_id}

### `/meetings/[id]`

- GET /v1/audio/candidates
- GET /v1/audio/sessions/{session_id}/audio
- GET /v1/audio/sessions/{session_id}/audio/download
- GET /v1/audio/sessions/{session_id}/utterances
- GET /v1/users/search
- POST /v1/audio/candidates/{candidate_id}/approve
- POST /v1/audio/candidates/{candidate_id}/reject
- POST /v1/audio/sessions/{session_id}/retry-finalize
- POST /v1/auth/refresh

### `/meetings/analytics`

- GET /v1/audio/analytics
- POST /v1/auth/refresh

### `/meetings/templates`

- DELETE /v1/audio/templates/{template_id}
- GET /v1/audio/templates
- POST /v1/audio/templates
- POST /v1/auth/refresh

### `/messaging`

- GET /v1/departments
- GET /v1/me/permissions
- GET /v1/users
- POST /v1/auth/refresh
- POST /v1/notifications/manual-send

### `/org-tree`

- GET /v1/me/permissions
- GET /v1/org-tree
- GET /v1/users/{user_id}/profile
- POST /v1/auth/refresh

### `/performance-rating`

- GET /v1/users/leaderboard

### `/problems`

- GET /v1/problems/mine
- GET /v1/problems/requests/mine
- POST /v1/problems/requests/{request_id}/answer
- POST /v1/problems/requests/{request_id}/decline

### `/problems/[id]`

- DELETE /v1/problems/{case_id}
- GET /v1/problems/{case_id}
- GET /v1/problems/{case_id}/eligible-leaders
- GET /v1/problems/{case_id}/information-request-suggestions
- GET /v1/problems/{case_id}/messages
- GET /v1/problems/{case_id}/routes
- GET /v1/problems/{case_id}/timeline
- PATCH /v1/problems/{case_id}
- POST /v1/auth/refresh
- POST /v1/problems/{case_id}/escalate
- POST /v1/problems/{case_id}/information-requests
- POST /v1/problems/{case_id}/messages
- POST /v1/problems/{case_id}/remind
- POST /v1/problems/{case_id}/request-reopen
- POST /v1/problems/{case_id}/resolve
- POST /v1/problems/{case_id}/route-to-council
- POST /v1/problems/{case_id}/submit-to-leader
- POST /v1/problems/{case_id}/why-steps/{step_id}/answer

### `/problems/new`

- GET /v1/problems/{case_id}
- POST /v1/problems/
- POST /v1/problems/{case_id}/files
- POST /v1/problems/{case_id}/start-analysis

### `/profile`

- DELETE /v1/users/me/avatar
- GET /v1/districts/
- GET /v1/initiative/kpi/{user_id}
- GET /v1/task-sources
- GET /v1/telegram/link/status
- GET /v1/users/me
- GET /v1/users/me/performance
- PATCH /v1/users/me/profile
- POST /v1/auth/impersonate
- POST /v1/auth/impersonate/stop
- POST /v1/auth/me/password
- POST /v1/auth/refresh
- POST /v1/telegram/link/init
- POST /v1/users/me/avatar

### `/region/[[...slug]]`

- GET /v1/me/permissions
- GET /v1/region/grp
- GET /v1/region/matrix
- GET /v1/region/meta
- GET /v1/region/narx/overview
- GET /v1/region/narx/product/{product_id}
- GET /v1/region/overview/{tid}
- GET /v1/region/quality
- GET /v1/region/rank
- GET /v1/region/section
- GET /v1/region/series
- POST /v1/auth/refresh
- POST /v1/region/ai/query

### `/reports`

- GET /v1/departments
- GET /v1/me/permissions
- GET /v1/reports/kpi/export
- POST /v1/auth/refresh

### `/review`

- DELETE /v1/assistant/drafts/{draft_id}/tasks/{task_id}
- GET /v1/assistant/draft-groups
- GET /v1/assistant/draft-pending-count
- GET /v1/assistant/drafts/{draft_id}/events
- GET /v1/assistant/submissions
- GET /v1/audio/candidates
- GET /v1/audio/sessions
- GET /v1/me/permissions
- GET /v1/task-flow/assignable-users
- PATCH /v1/assistant/drafts/{draft_id}/tasks/{task_id}
- POST /v1/assistant/drafts/{draft_id}/fail
- POST /v1/assistant/drafts/{draft_id}/retry
- POST /v1/assistant/drafts/{draft_id}/route-all
- POST /v1/assistant/drafts/{draft_id}/tasks
- POST /v1/assistant/drafts/{draft_id}/tasks/{task_id}/route
- POST /v1/audio/sessions/{session_id}/retry-finalize
- POST /v1/auth/refresh
- WS event assistant.draft.changed
- WS event assistant.draft.created
- WS event assistant.draft.routed

### `/review/[sessionId]`

- GET /v1/audio/candidates
- GET /v1/audio/sessions/{session_id}/audio-stream
- GET /v1/audio/sessions/{session_id}/utterances
- GET /v1/users/search
- PATCH /v1/audio/sessions/{session_id}/speakers
- POST /v1/audio/candidates/{candidate_id}/approve
- POST /v1/audio/candidates/{candidate_id}/reject
- POST /v1/auth/refresh

### `/setup-2fa`

- POST /v1/auth/2fa/setup
- POST /v1/auth/2fa/verify
- POST /v1/auth/refresh

### `/staff`

- GET /v1/me/permissions
- GET /v1/staff/activity/rollup
- GET /v1/staff/inactive-logins
- GET /v1/staff/task-stats
- GET /v1/staff/tree
- POST /v1/auth/refresh

### `/startups`

- GET /v1/districts/
- GET /v1/me/permissions
- GET /v1/startups/
- PATCH /v1/startups/{startup_id}
- POST /v1/auth/refresh
- POST /v1/startups/
- POST /v1/startups/{startup_id}/status

### `/startups/[id]`

- DELETE /v1/startups/{startup_id}
- DELETE /v1/startups/{startup_id}/files/{file_id}
- DELETE /v1/startups/{startup_id}/links/{link_id}
- DELETE /v1/startups/{startup_id}/members/{member_id}
- GET /v1/districts/
- GET /v1/me/permissions
- GET /v1/startups/{startup_id}
- GET /v1/startups/{startup_id}/files/{file_id}
- PATCH /v1/startups/{startup_id}
- PATCH /v1/startups/{startup_id}/members/{member_id}
- POST /v1/auth/refresh
- POST /v1/startups/
- POST /v1/startups/{startup_id}/files
- POST /v1/startups/{startup_id}/links
- POST /v1/startups/{startup_id}/members
- POST /v1/startups/{startup_id}/status

### `/tasks`

- DELETE /v1/tasks/{task_id}/comments/{comment_id}
- DELETE /v1/tasks/{task_id}/files/{file_id}
- DELETE /v1/tasks/{task_id}/history/grants/{grant_id}
- GET /v1/calendar/holidays
- GET /v1/calendar/overlap
- GET /v1/calendar/work-config
- GET /v1/departments
- GET /v1/task-flow/assignable-users
- GET /v1/task-sources
- GET /v1/tasks
- GET /v1/tasks/form-fields/download-sample
- GET /v1/tasks/overdue-count
- GET /v1/tasks/workload-check
- GET /v1/tasks/{task_id}
- GET /v1/tasks/{task_id}/ancestors
- GET /v1/tasks/{task_id}/approvals
- GET /v1/tasks/{task_id}/cascade-preview
- GET /v1/tasks/{task_id}/comments
- GET /v1/tasks/{task_id}/descendant-responses
- GET /v1/tasks/{task_id}/descendants
- GET /v1/tasks/{task_id}/files
- GET /v1/tasks/{task_id}/files/{file_id}
- GET /v1/tasks/{task_id}/history
- GET /v1/tasks/{task_id}/history/can-view
- GET /v1/tasks/{task_id}/history/grants
- GET /v1/tasks/{task_id}/responses
- GET /v1/users
- PATCH /v1/tasks/{task_id}
- PATCH /v1/tasks/{task_id}/assignees
- PATCH /v1/tasks/{task_id}/comments/{comment_id}
- PATCH /v1/tasks/{task_id}/supervisors
- POST /v1/auth/refresh
- POST /v1/tasks
- POST /v1/tasks/form-fields/upload-sample
- POST /v1/tasks/{task_id}/approve
- POST /v1/tasks/{task_id}/assignees/{user_id}/status
- POST /v1/tasks/{task_id}/cancel
- POST /v1/tasks/{task_id}/comments
- POST /v1/tasks/{task_id}/files
- POST /v1/tasks/{task_id}/history/grants
- POST /v1/tasks/{task_id}/reject
- POST /v1/tasks/{task_id}/responses
- POST /v1/tasks/{task_id}/responses/{response_id}/reanalyze
- POST /v1/tasks/{task_id}/review
- POST /v1/tasks/{task_id}/status
- WS /ws/{user_id} (subscribe_task)
- WS event task.cancelled
- WS event task.comment_created
- WS event task.comment_deleted
- WS event task.comment_updated
- WS event task.created
- WS event task.deadline_changed
- WS event task.status_changed
- WS event task.updated

### `/tasks/kechikkan/bajarilgan`

- DELETE /v1/tasks/{task_id}/comments/{comment_id}
- DELETE /v1/tasks/{task_id}/files/{file_id}
- DELETE /v1/tasks/{task_id}/history/grants/{grant_id}
- GET /v1/calendar/holidays
- GET /v1/calendar/overlap
- GET /v1/calendar/work-config
- GET /v1/departments
- GET /v1/task-flow/assignable-users
- GET /v1/task-sources
- GET /v1/tasks
- GET /v1/tasks/form-fields/download-sample
- GET /v1/tasks/overdue-count
- GET /v1/tasks/workload-check
- GET /v1/tasks/{task_id}
- GET /v1/tasks/{task_id}/ancestors
- GET /v1/tasks/{task_id}/approvals
- GET /v1/tasks/{task_id}/cascade-preview
- GET /v1/tasks/{task_id}/comments
- GET /v1/tasks/{task_id}/descendant-responses
- GET /v1/tasks/{task_id}/descendants
- GET /v1/tasks/{task_id}/files
- GET /v1/tasks/{task_id}/files/{file_id}
- GET /v1/tasks/{task_id}/history
- GET /v1/tasks/{task_id}/history/can-view
- GET /v1/tasks/{task_id}/history/grants
- GET /v1/tasks/{task_id}/responses
- GET /v1/users
- PATCH /v1/tasks/{task_id}
- PATCH /v1/tasks/{task_id}/assignees
- PATCH /v1/tasks/{task_id}/comments/{comment_id}
- PATCH /v1/tasks/{task_id}/supervisors
- POST /v1/auth/refresh
- POST /v1/tasks
- POST /v1/tasks/form-fields/upload-sample
- POST /v1/tasks/{task_id}/approve
- POST /v1/tasks/{task_id}/assignees/{user_id}/status
- POST /v1/tasks/{task_id}/cancel
- POST /v1/tasks/{task_id}/comments
- POST /v1/tasks/{task_id}/files
- POST /v1/tasks/{task_id}/history/grants
- POST /v1/tasks/{task_id}/reject
- POST /v1/tasks/{task_id}/responses
- POST /v1/tasks/{task_id}/responses/{response_id}/reanalyze
- POST /v1/tasks/{task_id}/review
- POST /v1/tasks/{task_id}/status
- WS /ws/{user_id} (subscribe_task)
- WS event task.cancelled
- WS event task.comment_created
- WS event task.comment_deleted
- WS event task.comment_updated
- WS event task.created
- WS event task.deadline_changed
- WS event task.status_changed
- WS event task.updated

### `/tasks/kechikkan/bajarilmagan`

- DELETE /v1/tasks/{task_id}/comments/{comment_id}
- DELETE /v1/tasks/{task_id}/files/{file_id}
- DELETE /v1/tasks/{task_id}/history/grants/{grant_id}
- GET /v1/calendar/holidays
- GET /v1/calendar/overlap
- GET /v1/calendar/work-config
- GET /v1/departments
- GET /v1/task-flow/assignable-users
- GET /v1/task-sources
- GET /v1/tasks
- GET /v1/tasks/form-fields/download-sample
- GET /v1/tasks/overdue-count
- GET /v1/tasks/workload-check
- GET /v1/tasks/{task_id}
- GET /v1/tasks/{task_id}/ancestors
- GET /v1/tasks/{task_id}/approvals
- GET /v1/tasks/{task_id}/cascade-preview
- GET /v1/tasks/{task_id}/comments
- GET /v1/tasks/{task_id}/descendant-responses
- GET /v1/tasks/{task_id}/descendants
- GET /v1/tasks/{task_id}/files
- GET /v1/tasks/{task_id}/files/{file_id}
- GET /v1/tasks/{task_id}/history
- GET /v1/tasks/{task_id}/history/can-view
- GET /v1/tasks/{task_id}/history/grants
- GET /v1/tasks/{task_id}/responses
- GET /v1/users
- PATCH /v1/tasks/{task_id}
- PATCH /v1/tasks/{task_id}/assignees
- PATCH /v1/tasks/{task_id}/comments/{comment_id}
- PATCH /v1/tasks/{task_id}/supervisors
- POST /v1/auth/refresh
- POST /v1/tasks
- POST /v1/tasks/form-fields/upload-sample
- POST /v1/tasks/{task_id}/approve
- POST /v1/tasks/{task_id}/assignees/{user_id}/status
- POST /v1/tasks/{task_id}/cancel
- POST /v1/tasks/{task_id}/comments
- POST /v1/tasks/{task_id}/files
- POST /v1/tasks/{task_id}/history/grants
- POST /v1/tasks/{task_id}/reject
- POST /v1/tasks/{task_id}/responses
- POST /v1/tasks/{task_id}/responses/{response_id}/reanalyze
- POST /v1/tasks/{task_id}/review
- POST /v1/tasks/{task_id}/status
- WS /ws/{user_id} (subscribe_task)
- WS event task.cancelled
- WS event task.comment_created
- WS event task.comment_deleted
- WS event task.comment_updated
- WS event task.created
- WS event task.deadline_changed
- WS event task.status_changed
- WS event task.updated

### `/virtual-office`

- GET /v1/me/permissions
- GET /v1/virtual-office/department/{dept_id}
- GET /v1/virtual-office/me
- GET /v1/virtual-office/sessions
- GET /v1/virtual-office/sessions/{session_id}
- POST /v1/auth/refresh
- POST /v1/virtual-office/sessions/audio
- POST /v1/virtual-office/sessions/chat
- POST /v1/virtual-office/sessions/document

### `/virtual-office/history`

- GET /v1/me/permissions
- GET /v1/virtual-office/department/{dept_id}
- GET /v1/virtual-office/me
- GET /v1/virtual-office/sessions
- GET /v1/virtual-office/sessions/{session_id}
- POST /v1/auth/refresh
- POST /v1/virtual-office/sessions/audio
- POST /v1/virtual-office/sessions/chat
- POST /v1/virtual-office/sessions/document

## Web frontendda ishlatilmaydigan endpointlar

| Teg | Metod | Yo'l | Android |
|---|---|---|---|
| (teg yo'q) | GET | `/health` |  |
| admin | GET | `/v1/admin/notification-policies/{event_type}` |  |
| admin | GET | `/v1/admin/system-config` |  |
| ai | GET | `/v1/ai/hidden-blockers` |  |
| ai | GET | `/v1/ai/prioritized` |  |
| ai | GET | `/v1/ai/reassignment-suggestions` |  |
| ai | GET | `/v1/ai/risk-tasks` |  |
| ai-command-center | GET | `/v1/ai-command-center/actions/{action_id}` |  |
| ai-command-center | GET | `/v1/ai-command-center/cases/{case_id}/evidence/files/{evidence_id}` |  |
| ai-command-center | GET | `/v1/ai-command-center/cases/{case_id}/graph` |  |
| ai-command-center | GET | `/v1/ai-command-center/cases/{case_id}/timeline` |  |
| ai-command-center | GET | `/v1/ai-command-center/council-runs/{run_id}/events` |  |
| ai-command-center | GET | `/v1/ai-command-center/missions/{mission_id}` |  |
| ai-command-center | GET | `/v1/ai-command-center/missions/{mission_id}/snapshots` |  |
| ai-command-center | POST | `/v1/ai-command-center/actions/{action_id}/confirm` |  |
| ai-command-center | POST | `/v1/ai-command-center/actions/{action_id}/reject` |  |
| ai-command-center | POST | `/v1/ai-command-center/actions/{action_id}/retry` |  |
| ai-command-center | POST | `/v1/ai-command-center/cases/{case_id}/actions` |  |
| ai-command-center | POST | `/v1/ai-command-center/cases/{case_id}/council` |  |
| ai-command-center | POST | `/v1/ai-command-center/cases/{case_id}/missions` |  |
| ai-command-center | POST | `/v1/ai-command-center/claims/{claim_id}/challenge` |  |
| ai-command-center | POST | `/v1/ai-command-center/missions/{mission_id}/activate` |  |
| ai-command-center | POST | `/v1/ai-command-center/missions/{mission_id}/close` |  |
| ai-command-center | POST | `/v1/ai-command-center/missions/{mission_id}/replan` |  |
| ai-command-center | POST | `/v1/ai-command-center/missions/{mission_id}/snapshots` |  |
| ai-command-center | PUT | `/v1/ai-command-center/actions/{action_id}` |  |
| assistant | GET | `/v1/assistant/draft-day-counts` |  |
| assistant | GET | `/v1/assistant/drafts` |  |
| assistant | GET | `/v1/assistant/drafts/{draft_id}` |  |
| assistant | GET | `/v1/assistant/drafts/{draft_id}/tasks` |  |
| assistant | GET | `/v1/assistant/submissions/{submission_id}` |  |
| assistant | GET | `/v1/assistant/submissions/{submission_id}/audio` |  |
| assistant | GET | `/v1/assistant/submissions/{submission_id}/files/{file_id}` |  |
| assistant | PATCH | `/v1/assistant/drafts/{draft_id}` |  |
| assistant | POST | `/v1/assistant/drafts/{draft_id}/route` |  |
| audio | GET | `/v1/audio/sessions/{session_id}/pipeline-status` |  |
| audio | GET | `/v1/audio/sessions/{session_id}/transcript` |  |
| audit | GET | `/v1/audit/export` |  |
| auth | POST | `/v1/auth/logout` | 📱 |
| blockers | POST | `/v1/blockers` | 📱 |
| blockers | POST | `/v1/blockers/{blocker_id}/resolve` | 📱 |
| dashboard-files | GET | `/v1/dashboard-files/submissions/{submission_id}/sheets` |  |
| data-reports | DELETE | `/v1/data-reports/{report_id}` |  |
| data-reports | GET | `/v1/data-reports` |  |
| data-reports | GET | `/v1/data-reports/{report_id}` |  |
| data-reports | GET | `/v1/data-reports/{report_id}/versions/{version_id}` |  |
| data-reports | GET | `/v1/data-reports/{report_id}/versions/{version_id}/file` |  |
| data-reports | PATCH | `/v1/data-reports/{report_id}` |  |
| data-reports | POST | `/v1/data-reports` |  |
| data-reports | POST | `/v1/data-reports/{report_id}/versions` |  |
| deadline-requests | GET | `/v1/deadline-requests` | 📱 |
| deadline-requests | GET | `/v1/deadline-requests/{request_id}` | 📱 |
| deadline-requests | POST | `/v1/deadline-requests/{request_id}/approve` | 📱 |
| deadline-requests | POST | `/v1/deadline-requests/{request_id}/reject` | 📱 |
| deadline-requests | POST | `/v1/tasks/{task_id}/deadline-request` | 📱 |
| departments | GET | `/v1/departments/{dept_id}` |  |
| majlis | DELETE | `/v1/majlis/{majlis_id}` |  |
| majlis | POST | `/v1/majlis/{majlis_id}/files` |  |
| notifications | DELETE | `/v1/notifications/devices/{device_id}` | 📱 |
| notifications | GET | `/v1/notifications/preferences` |  |
| notifications | PATCH | `/v1/notifications/devices/{device_id}/heartbeat` | 📱 |
| notifications | PATCH | `/v1/notifications/preferences` |  |
| notifications | POST | `/v1/notifications/devices` | 📱 |
| problems | GET | `/v1/problems/{case_id}/files/{file_id}` |  |
| problems | GET | `/v1/problems/{case_id}/why-steps` |  |
| problems | POST | `/v1/problems/requests/{request_id}/request-extension` |  |
| problems | POST | `/v1/problems/{case_id}/mark-read` |  |
| problems | POST | `/v1/problems/{case_id}/reporter-review` |  |
| problems | POST | `/v1/problems/{case_id}/reroute-request` |  |
| recurrences | GET | `/v1/recurrences/{rec_id}` |  |
| recurrences | POST | `/v1/recurrences` |  |
| recurrences | POST | `/v1/recurrences/{rec_id}/run-now` |  |
| removal-requests | GET | `/v1/removal-requests/{request_id}` |  |
| removal-requests | POST | `/v1/removal-requests/{request_id}/cancel` |  |
| staff | GET | `/v1/staff/activity` |  |
| staff | PATCH | `/v1/staff/users/{user_id}/manager` |  |
| startups | GET | `/v1/startups/{startup_id}/status` |  |
| tasks | GET | `/v1/tasks/{task_id}/children` | 📱 |
| tasks | GET | `/v1/tasks/{task_id}/removal-requests` |  |
| tasks | POST | `/v1/tasks/{task_id}/removal-request` | 📱 |
| users | GET | `/v1/users/me/notification-prefs` |  |
| users | GET | `/v1/users/{user_id}/avatar` |  |
| users | PATCH | `/v1/users/{user_id}/role` |  |
| users | POST | `/v1/users/me/fcm-token` |  |
| users | PUT | `/v1/users/me/notification-prefs` |  |
| voice | GET | `/v1/voice/summary` |  |
| voice | POST | `/v1/voice/tts` |  |

## Backendda yo'q chaqiruvlar

| Metod | URL | Chaqiruv joyi |
|---|---|---|
| POST | `/v1/tasks/{*}/removal-requests` | `shared/src/api/index.ts:340` |

## WS: frontend tinglaydi, backend yubormaydi

- `task.approval_completed`
- `task.approval_decided`
- `task.approval_pending`
- `task.deadline_changed`
- `task.escalated`
- `task.executor_removal_decided`
- `task.executor_removal_requested`
- `task.flag_cleared`
- `task.flag_set`
- `task.updated`
