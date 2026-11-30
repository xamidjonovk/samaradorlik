---
title: Virtual Office — Mobile Permission Gating
tags: [virtual-office, mobile, kotlin, android, rbac, permissions]
date: 2026-06-30
status: implemented
---

# Virtual Office — Mobile Permission Gating

Implemented permission-based access control for the Android virtual office feature,
mirroring the backend authority model (`virtual_office:view` / `virtual_office:manage`).
Mobile app now fetches permissions at boot and gates navigation + interactions accordingly.

> [!success] Outcome
> Android VO feature respects the same RBAC as web and backend. Users without
> `virtual_office:view` cannot see the VO tab. Users with view-only (no manage)
> cannot record audio or send messages. Permission fetch is fail-closed.

## Architecture

### Permission source of truth

Backend `GET /v1/me/permissions` (introduced in [[RBAC — Dynamic Permissions Plan]])
returns a flat set of permission keys granted to the current user by role + override.

Two VO permissions:
- `virtual_office:view` — can view office, department structure, messages, history
- `virtual_office:manage` — can create tasks via voice/chat/document agent

### Boot sequence

`BootBridgeViewModel` now fetches permissions as part of `BootState.Ready`:

```
1. Authenticate user (existing flow)
2. Call PermissionsRepository.fetch() → GET /me/permissions
3. Store in BootState.Ready(permissions: Set<String>)
4. Fail-closed: empty Set on network error, user sees empty nav
```

Error: no dialog, nav loads with **no VO tab** (cannot access VO with empty perms).

### Navigation gating

`HokimiyatNavHost`:
- Check `permissions.contains("virtual_office:view")`
- If false: skip `Route.VirtualOffice` from nav graph, `FloatingTabBar` hides VO tab
- If true: render VO screen, pass `canManage = permissions.contains("virtual_office:manage")`

`FloatingTabBar`:
- Tab has `requiredPermission: String?` field
- VO tab sets `requiredPermission = "virtual_office:view"`
- Tab is filtered from UI if user lacks the permission

### Screen behavior

`VirtualOfficeScreen`:

**View-only mode** (view=true, manage=false):
- Microphone button disabled
- Chat input disabled
- Read-only banner: "Siz faqat ma'lumotlarni ko'rishingiz mumkin" (view-only notice)
- Department + message history still visible

**Full manage mode** (manage=true):
- Record audio → agent assignment task
- Send messages → agent assignment task
- Create document tasks

**No access** (view=false):
- Route bounces to Tasks (navigation guard in `HokimiyatNavHost`)

## Implementation details

### New modules

**`core:common` / `uz/hokimiyat/core/common/permission/Permissions.kt`**
- String keys: `VIRTUAL_OFFICE_VIEW`, `VIRTUAL_OFFICE_MANAGE`
- Helper fns: `canViewVirtualOffice()`, `canManageVirtualOffice()`

**`core:network` / `uz/hokimiyat/core/network/api/PermissionsApi.kt`**
- Retrofit interface: `GET /me/permissions` → `MePermissionsResponse`
- Response wraps `permissions: Set<String>`

**`core:data` / `uz/hokimiyat/core/data/repository/PermissionsRepository.kt`**
- `fetch(): Result<Set<String>>` — calls API, maps to set, handles errors

### Modified files

- **`core:network` / `NetworkModule`** — provide `PermissionsApi`
- **`app` / `BootBridgeViewModel`** — fetch in ready-phase, store in BootState.Ready
- **`app` / `AuthGuard`** — thread permissions through
- **`app` / `MainActivity`** — pass permissions to nav composable
- **`app` / `HokimiyatNavHost`** — guard `Route.VirtualOffice`, pass `canManage` param
- **`app` / `FloatingTabBar`** — check `Tab.requiredPermission`, filter
- **`feature:virtual-office` / `VirtualOfficeRoute`** — accept `canManage: Boolean` parameter
- **`feature:virtual-office` / `VirtualOfficeScreen`** — disable mic+chat if view-only, show notice
- **`core:i18n` / `strings.xml` + `strings-en/strings.xml`** — add `vo_view_only_notice`

## Quality gates

- All affected Gradle modules compile clean under JDK 17:
  - `:core:common`
  - `:core:network`
  - `:core:data`
  - `:feature:virtual-office`
  - `:app`
- No changes to backend API (permissions already seeded in [[Virtual Office — Merge]])
- Frontend web already uses `useHasPermission("virtual_office:view")` (gated in sidebar + route)

## Related

- [[Virtual Office — Merge]] — backend + web + mobile overview
- [[RBAC — Dynamic Permissions Plan]] — permission keys, role-permission matrix, API
- [[Virtual Office — Subtree Depth]] — department membership rule update

## Next steps

If `GET /me/permissions` is not yet deployed on the backend, sync with ops:
```bash
alembic upgrade head
```

Mobile app will cache permissions per boot. If permission is revoked mid-session,
user will not be locked out until next restart. Per-request permission checks
on VO API calls (already done by backend) are the fallback.
