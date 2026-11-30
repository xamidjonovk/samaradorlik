---
title: Telegram Account Linking — Design
tags: [feature, telegram, auth, spec]
date: 2026-07-28
status: approved
---

# Telegram Account Linking — Design

> [!success] Approved
> Phase 1 scope: **linking only**. Notifications and in-bot task actions are deferred to later specs.

## Goal

On first login, a user links their Telegram account so the system can push task
notifications there later. This spec covers the linking handshake only — binding
a Telegram `user_id` to a platform user, proven by a server-issued nonce token
and a verified shared contact.

## Scope

**In:** deeplink issuance, nonce token, long-poll bot worker, `/start` handler,
contact-share verification, binding, link status, first-login + settings entry
(web + mobile).

**Out (later specs):** pushing notifications to Telegram, in-bot task CRUD /
inline actions, unlink UX polish.

## Flow

```mermaid
sequenceDiagram
    actor U as User
    participant W as Web/Mobile
    participant API as Backend API
    participant Bot as Bot worker (long-poll)
    participant TG as Telegram

    U->>W: First login (not linked)
    W->>U: Link screen, phone input (+998 ## ### ## ##)
    U->>W: Enter phone, confirm
    W->>API: POST /telegram/link/init {phone}
    API->>API: issue nonce token, store {token→user_id, phone, expiry, pending}
    API-->>W: deeplink t.me/<Bot>?start=<token>
    W->>U: Show deeplink (button + QR), poll status
    U->>TG: Tap → open Telegram → /start <token>
    Bot->>API: resolve token
    API-->>Bot: valid & pending → ask for contact
    Bot->>U: request "share contact"
    U->>Bot: share contact (phone)
    Bot->>API: verify shared phone == stored phone
    API->>API: match → bind telegram_user_id, status=linked
    API-->>Bot: linked / rejected
    Bot->>U: ✅ linked (or error)
    W->>API: poll status → linked
```

## Components

### DB
- New table **`telegram_link`**:
  - `id` (uuid, pk)
  - `token` (str, unique, base64url, ≤32 chars, single-use)
  - `user_id` (fk → users)
  - `phone` (str, normalized `+998########`)
  - `telegram_user_id` (bigint, nullable until bound)
  - `status` (enum: `pending | linked | expired | rejected`)
  - `created_at`, `expires_at` (default now + 15 min)
- **`users.telegram_user_id`** (bigint, nullable, unique) — read-through target
  after successful bind.
- Alembic migration chained off the **current single head** (see
  `Alembic single-head rule`).

### Backend domain — `backend/app/domains/telegram/`
- `models.py` — `TelegramLink`.
- `service.py` — `issue_token(user_id, phone)`, `resolve_token(token)`,
  `verify_and_bind(token, telegram_user_id, shared_phone)`. Token single-use,
  expiry-checked, phone normalized before compare.
- `router.py` — `POST /telegram/link/init` (auth'd, returns deeplink),
  `GET /telegram/link/status` (auth'd, current user link state).
- `schemas.py` — request/response models; phone validated to `+998########`.

### Bot worker
- New process/container: long-poll loop (`getUpdates`), no public URL.
- Handlers: `/start <token>` → resolve → prompt contact; contact message →
  `verify_and_bind`; fallbacks for expired/invalid/already-linked/no-token.
- Imports the telegram domain **service layer in-process** (same codebase); no
  duplicate business logic in the bot.
- Config: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` (env, supplied at deploy).

### Frontend (Next.js)
- First-login link screen: phone input masked `+998 ## ### ## ##`, submit →
  show deeplink button + QR, poll `link/status`.
- Settings entry: "Link Telegram" (link/relink).

### Mobile (Kotlin)
- Same link screen; opens Telegram via intent to the deeplink.

## Error handling
- **Expired token** → bot replies expired, status `expired`; UI offers reissue.
- **Wrong contact** (shared phone ≠ stored) → reject, keep pending until expiry,
  bot asks to retry.
- **Already linked** → bot informs, no-op.
- **Token reuse** → single-use; second `/start` on a consumed token rejected.

## Testing
- Service unit: token issue, resolve, expiry, single-use consumption, phone
  normalization, bind success, phone-mismatch reject.
- Bot handler: mocked Telegram update for `/start <token>` and contact share
  (match + mismatch).

## Open decisions (resolved)
- Bot scope: **linking only** (phase 1).
- Identity carrier: **server-issued nonce token** (phone never in URL).
- Trigger: **first login, phone typed fresh** (+998 mask).
- Phone role: **stored + verified against shared contact**.
- Transport: **long-poll worker** (no public URL).

## Related
- [[Feature 2 — Task Response Relevance Analysis]] (notifications reuse)
- [[Feature 3 — Task Effort Estimate & Watchdog]] (Telegram delivery once linked)
