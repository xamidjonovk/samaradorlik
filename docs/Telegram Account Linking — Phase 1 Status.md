---
title: Telegram Account Linking — Phase 1 Status
tags:
  - telegram
  - auth
  - status
  - phase-1
date: 2026-07-29
status: shipped
---

# Telegram Account Linking — Phase 1 Status (2026-07-29)

Epic `samaradorlik-47k`, all 5 tasks closed. Links a platform user to their
Telegram account via a server-issued nonce deeplink + verified contact share.
Phase 1 is **linking only** — notifications and in-bot task actions are
deferred. Design: `docs/superpowers/specs/2026-07-28-telegram-account-linking-design.md`.

## Flow

```mermaid
sequenceDiagram
    actor U as User
    participant W as Web/Mobile
    participant API as Backend API
    participant Bot as telegram-bot (long-poll)

    U->>W: Link screen, phone +998 ## ### ## ##
    W->>API: POST /v1/telegram/link/init {phone}
    API-->>W: t.me/<Bot>?start=<token>  (single-use, 15 min)
    U->>Bot: /start <token>
    Bot->>API: resolve_token
    Bot->>U: request_contact keyboard
    U->>Bot: share contact
    Bot->>API: verify_and_bind(token, tg_user_id, phone)
    API->>API: phone match → users.telegram_user_id, status=linked
    W->>API: GET /v1/telegram/link/status → linked
```

## BD ↔ code map

| Task | What shipped |
|---|---|
| `47k.1` TG-1 | `telegram_link` table + `users.telegram_user_id`; migration `e9f0a1b2c3d4` |
| `47k.2` TG-2 | `domains/telegram/{models,schemas,service,api}.py`; 17 tests |
| `47k.3` TG-3 | `domains/telegram/bot.py` + `scripts/run_telegram_bot.py` + compose service; 14 tests |
| `47k.4` TG-4 | `TelegramLinkPanel.tsx`, `/link-telegram` page, Profil → Telegram tab |
| `47k.5` TG-5 | `TelegramApi.kt`, `TelegramRepository.kt`, `LinkTelegram{Screen,ViewModel}.kt` |

## Handshake invariants

> [!warning] These are enforced in `service.py`, not in the bot
> The bot holds **no** business logic — it only maps service exceptions to replies.

- **Single-use** — a bind sets `status=linked`; replaying `/start` raises `TokenAlreadyUsed`.
- **Expiry** — 15 min TTL (`LINK_TOKEN_TTL_MINUTES`); expiry is persisted on sight.
- **Reissue supersedes** — `issue_token` marks prior PENDING rows EXPIRED, so an
  old deeplink dies the moment a new one is issued.
- **Mismatch does NOT burn the token** — status stays PENDING so the user can
  retry sharing the right contact until expiry.
- **Phone normalization** — Telegram reports `998901234567` (no `+`), the web
  mask yields `+998 90 123 45 67`. Both normalize to `+998#########` before compare.
- **Forwarded contacts rejected** — `contact.user_id != from.id` means the user
  shared someone else's card; that proves nothing about their own number.
- **One Telegram account, one user** — guarded before write, since
  `users.telegram_user_id` is UNIQUE.

## Config

| Var | Consumer | Notes |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | `telegram-bot` only | From @BotFather. Worker logs an error and exits if unset. |
| `TELEGRAM_BOT_USERNAME` | `api` **and** bot | Without it `link/init` returns **503** — the API refuses to hand out a malformed deeplink. |
| `TELEGRAM_POLL_TIMEOUT` | `telegram-bot` | getUpdates long-poll seconds, default 30. |

> [!note] Both `api` and `telegram-bot` need `TELEGRAM_BOT_USERNAME`
> The bot worker dials out to api.telegram.org — no inbound port, no public
> URL, no webhook.

## Gotchas

> [!warning] Standalone workers must import `app.shared.db.registry`
> Found while building TG-3. A worker that imports only its own domain leaves
> the SQLAlchemy registry half-populated, and the first query dies with
> `InvalidRequestError: expression 'Department' failed to locate a name`.
> `app/shared/db/registry.py` eagerly imports every `models.py`; `bot.py` and
> `alembic/env.py` both pull it in. `alembic/env.py` had been missing
> `districts`, `initiative`, and `taskflow` — the registry now covers all 20.

> [!note] `alembic check` now reports drift in other domains
> The registry pulled districts/initiative/taskflow into autogenerate's view for
> the first time, exposing indexes those migrations create in raw SQL but never
> declare on the ORM models. `alembic upgrade`/`downgrade` are unaffected and
> verified. Tracked in **samaradorlik-dx7**; `test_audio_api.py` stub drift in
> **samaradorlik-16q**.

> [!note] Migration chained off `d8e9f0a1b2c3`
> That was the single true head. A naive grep suggests two heads, but
> `c7d8e9f0a1b2` is a 3-parent merge revision whose parents only appear in a
> multi-line tuple. `alembic heads` is the authority — see [[Alembic single-head rule]].

## Verification

- Backend: **31 tests pass** (`tests/test_telegram_link.py`, `tests/test_telegram_bot.py`).
- Migration: `upgrade → downgrade → upgrade` round-trips clean on the live DB.
- Frontend: `tsc --noEmit` clean; `/link-telegram` and `/profile` compile and serve 200.
- Mobile: `:app` builds and installs on an Android device.
- E2E: issue → bind → `users.telegram_user_id` verified against the running stack.

> [!note] Mobile builds need JDK 17
> The system default (JDK 26) fails. Use
> `JAVA_HOME=/usr/lib/jvm/java-17-openjdk ./gradlew :app:testDebugUnitTest`.

> [!warning] The 31 telegram tests pass in isolation, not in a whole-suite run
> Six worker tests inject `app.*` stubs into `sys.modules` at import time and
> never restore them, so whichever module is collected next inherits an
> AsyncMock `app.shared.db.session` (`db.execute()` returns a coroutine).
> `test_audio_api.py` was repaired under this epic; the other five are tracked
> in **samaradorlik-u7n**. Repro:
> `pytest tests/test_stt_worker.py tests/test_telegram_link.py`
> fails, reverse order passes. Baseline suite health is unchanged by 47k
> (294 failed / 137 passed before and after) — see **samaradorlik-ai4**.

## Not done (phase 2+)

- Pushing notifications to Telegram (reuses this binding).
- In-bot task CRUD / inline actions.
- Unlink UX (relink works; there is no explicit "unlink" endpoint).

## Follow-up: the gate was never wired (epic samaradorlik-qdt)

Phase 1 shipped the link screen but left it **orphaned** — reachable only from
Settings, so a fresh user was never asked to link. Three fixes closed the loop:

**`telegram_linked` on the client (qdt.1).** `users.telegram_user_id` is an
internal id and was never exposed, so the client had nothing to gate on. Both
`UserOut` (`/users/me`) and `UserBrief` (`/auth/login`) now carry a derived
`telegram_linked: bool`.

> [!warning] Do not confuse `telegram_linked` with `telegram`
> `User.telegram` is a legacy free-text profile/contact field and says nothing
> about linking. Only `telegram_linked` reflects a completed handshake.

> [!note] Derived in a `mode="before"` model validator, not in `from_user()`
> Call sites are split: `admin.py:809` and `taskflow/api.py:44` build `UserOut`
> via bare `model_validate()`, so a flag computed only inside `from_user()`
> would leave those endpoints silently reporting `false`. Shared helper lives in
> `app/shared/identity/telegram_linked.py` (pure stdlib/Pydantic, so
> import-linter contract 1 still holds). The ORM row is wrapped in a
> read-through proxy rather than mutated — assigning the derived attribute to a
> SQLAlchemy row would dirty the session.

**Post-login gate (qdt.2).** Web gates in the `(app)` layout guard, which
already fetches `/users/me` — that one site covers plain login, 2FA setup and
forced password change alike. Mobile routes through a single
`postAuthDestination(user)` helper used by all three `onAuthenticated`
callbacks in `HokimiyatNavHost.kt`.

> [!note] Soft gate, by design
> Linking is still not a hard blocker. "Keyinroq" sets a **sessionStorage**
> flag (`dismissTelegramPrompt()` in `frontend/src/lib/auth.ts`) so the prompt
> is suppressed for the rest of the browser session but returns on next
> sign-in. Without that flag the guard would bounce a declining user straight
> back to the link screen on every load.

> [!warning] Mobile back-stack trap
> `LinkTelegramScreen`'s `onBack` was a bare `popBackStack()`. As the post-auth
> landing the auth screen is already popped, so the stack is empty and back
> would **close the app**; it now falls through to `Route.Tasks` when
> `popBackStack()` returns false.

**Prod worker (qdt.3).** See [[Deploy — Production Compose]] — `telegram-bot`
was missing from `docker-compose.prod.yml`, so prod deeplinks never flipped to
linked.

### Verification

- Backend: `tests/test_telegram_link.py` **19 pass** (2 new: `/users/me` flag
  round-trip, and both `UserOut`/`UserBrief` build paths agreeing).
- Full suite unchanged vs baseline: **193 failed / 262 passed** before,
  **193 failed / 264 passed** after (+2 = the new tests). The 193 are the
  pre-existing isolation failures above, not regressions.
- Frontend `tsc --noEmit` clean; `:app` + `:core:network` compile clean on JDK 17.
- `docker compose -f docker-compose.prod.yml config` validates.
