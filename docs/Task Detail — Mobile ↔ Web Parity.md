---
title: Task Detail — Mobile ↔ Web Parity
tags: [tasks, mobile, platform, parity]
date: 2026-07-04
status: active
---

# Task Detail — Mobile ↔ Web Parity

Aligns the Android task-detail screen ([[Task Flow — Multi-Executor Review]])
with the web `TaskDrawer`, which is the source of truth. Web already renders
the full field/action set; mobile was missing several.

## What was added (data already available on-device)

> [!success] Closed with zero backend changes
> All fields below were either already cached in Room or fetchable via an
> existing repository method — only mapping + UI + strings were missing.

| Web field / action | Mobile gap → fix |
|---|---|
| **Type badge** (`TYPE_LABEL`) | `TaskDetailModel.type` mapped from `TaskEntity.type`; outline pill in header. |
| **Per-assignee status badge** | `TaskDetailAssignee.status` mapped from `TaskAssigneeEntity.status`; status chip per row. |
| **Per-assignee notification outcome** | `notificationOutcome` + `notificationSkipReason` mapped; chip + "Bildirishnoma: …" line. |
| **Locked banner** (`isLocked`) | Rendered when `status == Locked`. |
| **Approvals section** (`Tasdiqlovchi`) | `TaskRepository.listApprovals` fetched when `status == in_review`; latest round L0 row. |
| **"Men bajardim"** (self-complete, §5) | `updateAssigneeStatus(..,"completed")`; gated `in_progress` + own row not done. |
| **Send-to-review gate hint** | Shown when not all executors COMPLETED. |
| **Approve / Reject CTA** (`canApproveNow`, §4) | `approve` / `reject` repo methods; reject opens a ≥3-char reason form. |

## Approximations & known gaps

> [!warning] Gated server-side, approximated client-side
> `canApproveReject` uses **creator identity + `status == in_review`** because
> the pending-approver pointer (`pending_approval.approver_id`) is **not** on
> `TaskDto` / Room. The backend re-checks on submit, so a non-approver simply
> gets a 4xx surfaced in the approval error banner.

Deferred (need backend/DTO/entity work, not shippable from mobile alone):

- **Cancellation reason** + **`cancelled_at`** timestamp — not on `TaskDto`.
- **Removal request** ("Olib tashlashni so'rash") — no API/repo endpoint.

## Files touched

- `feature/tasks/ui/detail/TaskDetailUiState.kt` — model fields, `TaskApprovalModel`, new state flags.
- `feature/tasks/ui/detail/TaskDetailViewModel.kt` — mapping, `refreshApprovals`, self-complete / approve / reject actions.
- `feature/tasks/ui/detail/TaskDetailScreen.kt` — type badge, locked card, assignee badges, approver card, action zone.
- `feature/tasks/ui/list/TaskLabels.kt` — `typeLabel`, `notifyLabel`, `notifyChipColors`, `approvalDecisionLabel`, `approvalDecisionColors`.
- `core/i18n/.../values{,-en}/strings.xml` — parity strings.
