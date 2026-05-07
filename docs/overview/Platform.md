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
├── navigation/  # Jetpack Compose Navigation graph
└── push/        # FCM push notification handling
```

## Key capabilities

- **Auth:** JWT login against same `/api/v1` backend, TOTP 2FA
- **Navigation:** Compose Navigation — screen routing
- **Push:** Firebase FCM integration for task notifications
- **DI:** Hilt for dependency injection

## Build artifacts

`platform/app/build/` — standard Android build output (apk, dex, resources). Not committed to git.

## API

Consumes same FastAPI backend as frontend. No separate mobile API.

> [!note]
> Platform is early-stage — only auth, navigation, and push are implemented. Full task management screens not yet present.
