---
title: Mobile — FloatingTabBar Overlap Fix
tags:
  - mobile
  - android
  - compose
  - ui
status: completed
date: 2026-07-03
---

## Problem

The FloatingTabBar overlay in the mobile app (Compose) was hiding the last rows of content on three screens:
- Notifications screen
- Calendar screen (selected day task list)
- More screen

The issue: the task list screen had reserved a 120dp bottom gutter + system navigationBars inset to clear the floating tab bar, but the other three screens had not applied the same pattern, resulting in full or partial content overlap.

## Root Cause

FloatingTabBar uses `Box + BottomCenter` positioning in [[HokimiyatNavHost]]. The LazyColumn instances on affected screens did not account for:
1. The 120dp floating bar height (vs varying amounts: 12dp, 96dp)
2. The system navigation bar inset (gesture-nav gap on modern Android)

When users scrolled to the bottom, the last task/notification/menu item would disappear behind the floating bar.

## Solution

Standardized bottom padding across all three screens to match the task list pattern:

```kotlin
val navBottom = WindowInsets.navigationBars
    .asPaddingValues()
    .calculateBottomPadding()

LazyColumn(
    contentPadding = PaddingValues(
        // ... other sides ...
        bottom = 120.dp + navBottom,
    ),
    // ...
)
```

## Files Changed

- `platform/app/src/main/kotlin/uz/hokimiyat/platform/navigation/MoreScreen.kt`
  - Was: `bottom = 120.dp` (missing navbar inset)
  - Now: `bottom = 120.dp + navBottom`

- `platform/feature/calendar/src/main/kotlin/uz/hokimiyat/feature/calendar/ui/CalendarScreen.kt`
  - Was: `bottom = 96.dp` (partial overlap, no navbar inset)
  - Now: `bottom = 120.dp + navBottom`

- `platform/feature/notifications/src/main/kotlin/uz/hokimiyat/feature/notifications/ui/NotificationsScreen.kt`
  - Was: `bottom = 12.dp` (full overlap)
  - Now: `bottom = 120.dp + navBottom`

## Verification

- JDK-17 compile gates passed for all affected modules (`:feature:calendar`, `:feature:notifications`, `:app` compileDebugKotlin)
- Not tested on emulator (compile verification only)
- Pattern matches existing task list implementation for consistency

## Related

- [[HokimiyatNavHost]] — FloatingTabBar positioning and BottomCenter anchor
- [[Mobile Design — Compose Layout]] (if future patterns exist)
