---
title: Auth — First-Login Gate Redirect Trap
tags: [auth, telegram, frontend, troubleshooting, docker]
date: 2026-09-21
status: shipped
---

# Auth — First-Login Gate Redirect Trap

> [!warning] Symptom that lies
> "Login succeeds but I'm sent back to the login page."
> The URL is almost certainly **`/link-telegram`**, not `/login`. That page
> renders a *"🔑 Parolingizni o'zgartiring"* form, which reads like a login
> screen — but the sidebar, user name and role are all rendered behind it.
> **You are logged in.**

## The gate

`frontend/src/app/(app)/layout.tsx` redirects into `/link-telegram` when
**either** condition holds:

```ts
const needsPasswordChange = !me.password_changed_at;
if ((me.telegram_linked === false || needsPasswordChange) && ...)
  router.replace("/link-telegram");
```

It is an **OR**. Fixing only one half does not release the gate.

| Field | Seeded `admin` had | Fix |
|---|---|---|
| `password_changed_at` | `NULL` | change password once, or set the column |
| `telegram_linked` | `false` | requires a **real** Telegram account — cannot be faked |

Because a seeded admin has no Telegram account, the gate fires on **every**
login, forever. The only escape is the "Keyinroq" button.

## What was wrong

"Keyinroq" stored its dismissal in `sessionStorage`, so it was forgotten the
moment the browser session ended — re-trapping the user on the next sign-in.
This is why it "worked in Chrome but not Brave": Chrome merely had the key
left over from an earlier click; Brave had never been given one. **No
browser-specific bug** — verified side by side over CDP, identical behaviour.

Now keyed per user in `localStorage` (`frontend/src/lib/auth.ts`):

```
telegram_prompt_dismissed:<user_id>
```

with a `sessionStorage` fallback for private mode. The prompt still appears
once per user; it just stops nagging every session.

> [!note] Deliberately unchanged
> The OR condition itself was left alone. Making the gate stop prompting
> Telegram-less admins entirely is a product decision, not a bug fix.

## The other trap — stale container

While debugging this, frontend source edits had **no effect**. Cause:

```bash
docker inspect hokimiyat_frontend --format '{{.Config.Image}}|{{json .Config.Cmd}}'
# hokimiyat_frontend:prod|["node","frontend/server.js"]   ← baked, no mounts
```

A running `hokimiyat_frontend:prod` is a **standalone production build with no
bind mounts** — `frontend/` and `shared/` changes are not live, and an empty
`/app/frontend/node_modules` is normal for that layout (Next.js standalone
bundles its deps), *not* a broken install.

For live frontend work:

```bash
docker compose up -d frontend   # dev target, bind-mounted, pnpm dev
```

> [!note] Debugging technique that settled it
> Neither browser exposed a debug port. Launching a throwaway instance against
> a scratch profile made the real flow observable without touching the user's
> browsers:
> ```bash
> chrome --remote-debugging-port=9222 --user-data-dir=/tmp/prof about:blank
> ```
> Driving it over CDP showed login → 200, cookies set, and the landing URL was
> `/link-telegram` all along.

See also [[Telegram Account Linking — Phase 1 Status]],
[[Auth — Admin Impersonation]], [[Deploy — Production Compose]].
