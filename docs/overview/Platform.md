---
title: Platform (Android)
tags: [android, kotlin, mobile, platform]
date: 2026-05-07
status: current
---

# Platform — Android (Kotlin)

**Path:** `platform/`
**Package:** `uz.hokimiyat.platform`
**Language:** Kotlin
**Build:** Gradle (KSP, Hilt DI)

## Source layout

```
platform/app/src/main/kotlin/uz/hokimiyat/platform/
├── auth/        # Login, token management, 2FA
├── di/          # Hilt dependency injection modules
├── navigation/  # Jetpack Compose Navigation graph + MoreScreen
└── push/        # FCM push notification handling

platform/core/i18n/src/main/res/
├── values/strings.xml         # Default locale: Uzbek (uz)
└── values-en/strings.xml      # English fallback
```

## Key capabilities

- **Auth:** JWT login against same `/api/v1` backend, TOTP 2FA
- **Navigation:** Compose Navigation — screen routing. `MoreScreen` renders the profile card (name, role label) and non-tab module links (Kanban, Reports, Settings, optional admin items).
- **Push:** Firebase FCM integration for task notifications
- **DI:** Hilt for dependency injection

## Role label mapping (MoreScreen)

`MoreScreen.kt:354–362` maps backend role strings to localized string resources:

| Backend value | String resource | UZ | EN |
|---|---|---|---|
| `super_admin` | `role_super_admin` | Super admin | Super admin |
| `rahbar` | `role_rahbar` | Rahbar | Director |
| `bolim_boshlighi` | `role_bolim_boshlighi` | Bo'lim boshlig'i | Department head |
| `reviewer` | `role_reviewer` | Ko'rib chiquvchi | Reviewer |
| `xodim` | `role_xodim` | Xodim | Employee |
| `kuzatuvchi` | `role_kuzatuvchi` | Kuzatuvchi | Observer |

Unknown values fall back to `role_xodim`.

> [!note]
> i18n uses a custom `{name}` placeholder syntax (not Android `%s` format strings). Substitution happens at call site via the `LocaleManager` utility, not via `getString(R.string.foo, arg)`. Do not use `String.format` with these resources.

## Build artifacts

`platform/app/build/` — standard Android build output (apk, dex, resources). Not committed to git.

## API

Consumes same FastAPI backend as frontend. No separate mobile API.

> [!note]
> Platform is early-stage — auth, navigation (MoreScreen), and push are implemented. Full task management screens not yet present.

## Related

- [[RBAC — Migration Inventory]] — reviewer role DB fix and cross-layer coverage table
- [[Voicely Redesign — Mobile Theme & Customization]] — Compose theme system, task list/detail redesign, runtime UI customization
