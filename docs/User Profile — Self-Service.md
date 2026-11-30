---
title: User Profile — Self-Service
tags: [users, profile, rbac, minio, frontend, backend]
date: 2026-06-29
status: shipped
---

# User Profile — Self-Service

Admins create every user **account**; the user may only edit their own
**profile**: avatar image, full name, age (via birth date), gender, and contacts
(phone, email, telegram, address = district + street line). Role, level,
department, username and `is_active` are **not** self-editable.

> [!note] Account vs profile
> Account creation stays admin-only (`POST /users`, gated by `admin:users`).
> The self-service surface is a separate, non-privileged path keyed on the
> current user only.

## Data model

New columns on `users` (migration `t1a000profile01`, down_revision
`s2a000voffice02`):

| Column | Type | Notes |
|---|---|---|
| `avatar_key` | `VARCHAR(255)` | MinIO object key in `MINIO_BUCKET`; never store a URL |
| `birth_date` | `DATE` | Store DOB; age derived on read so it never goes stale |
| `gender` | `VARCHAR(10)` | `CHECK IN ('male','female')`; validated by `Gender` enum at the edge |
| `telegram` | `VARCHAR(64)` | |
| `address_district_id` | `UUID` | FK → `districts.id` `ON DELETE SET NULL` |
| `address_line` | `VARCHAR(255)` | Free street/house text |

`phone`, `email`, `full_name` already existed.

## Backend

`backend/app/domains/users/`

- **`schemas.py`** — `Gender` enum, `ProfileSelfUpdate` (whitelist of
  self-editable fields), and `UserOut.from_user()` which computes `avatar_url`
  (presigned) + `age` from `birth_date`. All `UserOut.model_validate(...)` call
  sites were swapped to `UserOut.from_user(...)` so avatar/age appear everywhere.
- **`api.py`**
  - `PATCH /users/me/profile` → `get_current_user` only. Applies only provided
    keys; pre-checks phone/email uniqueness (clean 409) and validates the
    district FK (400 on unknown).
  - `POST /users/me/avatar` → multipart; accepts JPEG/PNG/WebP ≤ 5MB; uploads
    via `put_object` to `avatars/<user_id>.<ext>`; replaces a prior key.
  - `DELETE /users/me/avatar` → clears avatar.

Object storage reused from `app.shared.storage` (`put_object`,
`presigned_get_url`, `delete_object`). `presigned_get_url` is local HMAC signing
(no network), so generating it per row in list endpoints is cheap.

## Frontend

- **`shared/src/types`** — `User` extended with profile fields; added `Gender`
  and `ProfileSelfUpdate`.
- **`shared/src/api`** — `usersApi.updateMe` / `uploadAvatar` / `deleteAvatar`.
  `districtsApi.list()` already existed (`GET /districts/`).
- **`frontend/src/app/(app)/profile/page.tsx`** — self-service form: avatar
  upload/remove, full name, birth date (+ live age), gender, phone, email,
  telegram, district picker + address line. Read-only: login, role.
- **`frontend/src/app/(app)/layout.tsx`** — header user chip now shows
  `avatar_url` (initials fallback) and links to `/profile`.

## Address = district picker

Reuses the flat `districts` table (14 Toshkent viloyati tumanlar). There is no
region→district hierarchy — the whole system is one viloyat, so "region" is
implicit and only the district is selected.

> [!warning] Districts seed gap
> On the dev DB the `districts` table existed but was **empty** — migration
> `ff06aa07bb08` created the table but its seed rows were absent (DB likely
> stamped to head without replaying data). This also breaks the **startups**
> district picker. Manually reseeded the 14 districts. Tracked as a bug
> (`samaradorlik` districts-unseeded). Verify fresh-deploy `db-init` replays the
> seed and reseed any other live envs.

## Status / follow-ups

- [x] Backend model + migration + endpoints (tested: age compute, district
  validate, avatar upload/type/size, uniqueness 409)
- [x] Frontend types, api, `/profile` page, header link
- [x] Mobile editable profile screen (`platform`) — `AuthUser` extended; new
  `users/me` + `users/me/profile` + `users/me/avatar` calls in `UserApi`,
  `DistrictApi`, `ProfileRepository`; `EditProfileScreen`/`EditProfileViewModel`
  + `Route.EditProfile`; `ProfileCard` now clickable with Coil avatar. Compiles
  via `:app:compileDebugKotlin` (JDK 17 — JDK 26 breaks the Kotlin compiler).
- [ ] Confirm districts seed across environments.

## Mobile notes

- The Android app had **no `/auth/me`** route server-side (it was calling a
  non-existent endpoint); the profile flow uses `GET users/me` instead, which is
  the real source of truth (`UserProfileOut`).
- Kotlin has **nested block comments** — a `/*` inside a KDoc (e.g. writing
  `users/me/*`) opens a nested comment and breaks the file.
- Build requires **JDK 17** (`/usr/lib/jvm/java-17-openjdk`); the machine
  default JDK 26 makes the Kotlin compiler throw `IllegalArgumentException: 26.0.1`.

Related: [[Audio System — Human Review Gate]] (same RBAC/permission patterns).
