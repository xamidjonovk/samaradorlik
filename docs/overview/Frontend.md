---
title: Frontend Structure
tags: [frontend, nextjs, react, typescript]
date: 2026-05-07
status: current
---

# Frontend — Next.js 15

**Path:** `frontend/`
**Framework:** Next.js 15.1 (App Router, Turbopack dev)
**Language:** TypeScript 5
**UI:** Tailwind CSS + shadcn/ui (Radix primitives)
**State:** Zustand + TanStack Query v5
**Forms:** react-hook-form + Zod

## App structure

```
frontend/src/
├── app/
│   ├── (auth)/              # Auth route group (no sidebar)
│   │   ├── login/           # Login page
│   │   ├── setup-2fa/       # TOTP 2FA setup
│   │   └── change-password/ # Forced on first login
│   ├── (app)/               # Main app (authenticated)
│   │   ├── dashboard/       # KPI dashboard + charts (recharts)
│   │   ├── tasks/           # Task list + detail drawer
│   │   ├── kanban/          # Kanban board (dnd-kit)
│   │   ├── calendar/        # Business calendar view
│   │   ├── reports/         # Reports page (xlsx/pdf download)
│   │   ├── messaging/       # In-app messaging
│   │   └── admin/           # Admin panel pages:
│   │       ├── users/           # User management
│   │       ├── departments/     # Department management
│   │       ├── recurrences/     # Recurring task config
│   │       ├── notifications/   # Notification config
│   │       ├── notification-log/
│   │       ├── notification-monitoring/
│   │       ├── manual-fcm-users/
│   │       ├── audit/           # Audit log viewer
│   │       ├── calendar/        # Holiday/working-day admin
│   │       ├── removal-requests/
│   │       ├── assignment-locks/
│   │       └── task-history-grants/
│   ├── layout.tsx           # Root layout
│   ├── page.tsx             # Root redirect
│   └── providers.tsx        # TanStack Query + Zustand providers
├── components/
│   ├── ui/                  # shadcn/ui base components
│   ├── tasks/               # Task-specific components
│   │   ├── TaskDrawer.tsx   # Slide-out task detail panel
│   │   ├── CreateTaskForm.tsx
│   │   ├── CommentThread.tsx
│   │   ├── TaskHistoryPanel.tsx
│   │   └── TaskHistoryGrantsDialog.tsx
│   ├── kanban/KanbanViewBar.tsx
│   └── notifications/NotificationBell.tsx
├── hooks/
│   ├── use-toast.ts
│   ├── use-debounce.ts
│   └── use-comment-seen.ts
├── lib/
│   ├── auth.ts              # Auth helpers (cookie, session)
│   ├── businessCalendar.ts  # Business day calculations
│   ├── taskStatus.ts        # Task status display logic
│   ├── taskTransitions.ts   # Allowed status transitions
│   ├── ws.ts                # WebSocket client (realtime updates)
│   └── utils.ts             # clsx/tailwind-merge
└── store/
    ├── authStore.ts         # Zustand auth state
    └── taskStore.ts         # Zustand task state
```

## Key libs

| Lib | Use |
|---|---|
| `@dnd-kit/core` | Kanban drag-and-drop |
| `recharts` | Dashboard charts |
| `date-fns` + `date-fns-tz` | Date formatting, TZ handling |
| `qrcode.react` | 2FA QR code display |
| `zustand` | Global client state |
| `@tanstack/react-query` | Server state + caching |
| `zod` | Form + API response validation |

## Shared workspace package

`shared/` — workspace package `@hokimiyat/shared`, TypeScript types/utils shared between frontend and potentially other consumers. Mounted in Docker at `/app/shared`.

## API connection

- REST: `NEXT_PUBLIC_API_URL` → `https://<host>/api/v1`
- WebSocket: `NEXT_PUBLIC_WS_URL` → `wss://<host>/ws`
