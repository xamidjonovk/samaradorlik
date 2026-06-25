---
title: RBAC — E2E Smoke Runbook
tags: [rbac, testing, smoke, e2e]
date: 2026-05-12
status: active
---

# RBAC — E2E Smoke Runbook

Manual smoke test for the full Dynamic RBAC stack (projects-19jo). No Playwright in repo yet — run these steps after any deploy or permission-system change.

> [!note]
> Cache TTL is 60 seconds. After changing permissions, either wait 60s or rely on the write-path invalidation that immediately DELetes the affected Redis key. The UI uses `staleTime: 60_000` — a hard refresh or `queryClient.invalidateQueries` triggers an immediate re-fetch.

## Prerequisites

- Running stack (`docker-compose up`).
- At least two users:
  - `super_admin_user` with role `super_admin`
  - `bolim_test` with role `bolim_boshlighi`
  - `xodim_test` with role `xodim`
- Both users can log in.

---

## Scenario A — Role matrix: toggle task:create for bolim_boshlighi

### Step 1: Log in as super_admin

Navigate to `/login`, enter super_admin credentials.

### Step 2: Navigate to /admin/permissions

Sidebar entry "Ruxsatlar" should be visible. Click it.

### Step 3: Tab A — Rollar

Select the "Rollar" tab. The permission matrix loads. Locate row `task:create` in category `task`.

### Step 4: Uncheck task:create for bolim_boshlighi

Uncheck the checkbox under "Bo'lim Boshlig'i" column for `task:create`. Row turns amber (dirty indicator). Click "O'zgarishlarni saqlash".

**Expected:** Toast "Saqlandi — bolim_boshlighi ruxsatlari yangilandi."

### Step 5: Verify AuditLog

Navigate to `/admin/audit`. Filter `action = permission.role.update`, `entity_id = bolim_boshlighi`. A row should appear with:
- `new_data.diff.removed` contains `"task:create"`

### Step 6: Log in as bolim_test (separate browser/incognito)

Open incognito, navigate to `/login`, log in as `bolim_test`.

### Step 7: Verify UI gate

Navigate to `/tasks` or wherever the "Yangi topshiriq" button appears. The create button should be **hidden** (useHasPermission("task:create") returns false).

> [!note]
> If the UI still shows the button, wait up to 60s and hard-refresh. The server-side invalidation should have cleared the Redis key immediately, so a fresh /me/permissions fetch should return the updated set.

### Step 8: Verify server gate

In the browser devtools or via curl:
```
POST /v1/tasks  (with Authorization header)
```
Expected: `403 Forbidden` with `detail: "Missing permission: task:create"`.

### Step 9: Restore task:create

Back as super_admin, check `task:create` for `bolim_boshlighi` again. Save.

### Step 10: Verify bolim_test recovers

In the bolim_test incognito tab, hard-refresh. The create button should reappear. POST /v1/tasks should return `201`.

---

## Scenario B — User override: grant admin:audit to xodim_test

### Step 1: As super_admin, navigate to /admin/permissions Tab B

Click "Foydalanuvchilar" tab. Select `xodim_test` from the user picker.

### Step 2: Grant admin:audit

In the `admin:audit` row, change the state from "Default" to "Ruxsat" (Grant). Optionally enter a reason. Click "Saqlash".

**Expected:** Toast "Saqlandi — Foydalanuvchi ruxsatlari yangilandi."

### Step 3: Log in as xodim_test

Open incognito, log in as `xodim_test`. Navigate to `/admin/audit`.

**Expected:** Page renders (xodim_test now has admin:audit via user override).

### Step 4: Remove override

Back as super_admin, set `admin:audit` back to "Default" for `xodim_test`. Save.

### Step 5: xodim_test loses access

In xodim_test tab, hard-refresh `/admin/audit`.

**Expected:** 403 or redirect to access-denied view.

---

## Pass criteria

| Check | Expected |
|---|---|
| Role PUT saves via API | 200 OK |
| AuditLog row appears | action=permission.role.update, diff populated |
| UI gate hides button | Within 60s (or immediately after write invalidation) |
| Server gate returns 403 | Always — no cache bypass |
| Restore recovers access | Within 60s |
| User override grants access | Immediately |
| Removing override revokes access | Within 60s |

---

## Cache note

Write-path immediately calls `invalidate_role(role, db, redis)` which DELetes all `perms:user:{id}` keys for users with that role. The next request for any of those users rebuilds from DB and re-caches for 60s. So in practice, the change is effective on the next API request after the save, not after 60s.

The frontend `staleTime: 60_000` means the react-query cache may hold stale data for up to 60s **unless** the admin writes trigger `queryClient.invalidateQueries({ queryKey: ["me","permissions"] })` — which the UI mutations do. So the UI should update within one poll cycle if the save is done from the same browser session.
