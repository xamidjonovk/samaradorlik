---
title: Deploy — Production Compose
tags: [deploy, docker, infrastructure, nginx, production]
date: 2026-07-28
status: live
---

# Deploy — Production Compose (2026-07-28)

`docker-compose.prod.yml` (repo root) is a separate production compose file, added alongside `docker-compose.yml` (dev). It went through one feature commit and five same-day fix commits that changed image-build strategy, networking, and healthchecks.

> [!warning] Prod compose is TEMPORARY — dev compose is source of truth
> `docker-compose.prod.yml` is a temporary deploy artifact tuned to the current constrained server. Its divergences from dev (see below) are deliberate workarounds for that host, **not** the intended long-term topology. **All development work targets `docker-compose.yml` (dev).** Do not backport prod's cuts (no network isolation, no healthchecks, no local STT) into dev. When the server situation improves, prod is expected to re-converge toward dev.

> [!note] Scope
> This is general production deploy topology for the whole app (postgres, api, workers, frontend, nginx) — not audio-pipeline-specific. See [[Audio System — Docker Services]] for the audio worker services themselves.

> [!success] `stt-worker` intentionally absent from prod — Gemini-only STT
> Prod runs STT via the **Gemini API only, not local STT**. The local `stt-worker` (Kafka consumer of `audio.raw.chunks`) is deliberately excluded from `docker-compose.prod.yml`; on the constrained server there is no local STT model to run. Prod keeps `finalize-worker`, `ai-analysis-worker`, and `ai-task-agent-worker`. The Kafka audio-chunk pipeline described in [[Audio System — Docker Services]] is a dev-only path — prod transcription goes through the Gemini path in [[Virtual Office — Async Flow & STT Optimization]] and [[Audio System — Gemini Migration]]. (Update the prod header comment's exclude-list to name `stt-worker` too.)

## How to deploy

```bash
docker compose -f docker-compose.prod.yml --env-file .env-prod up -d --build
```

`.env-prod` is gitignored (`.gitignore:176`) — never commit it. All services pull config via `env_file: .env-prod`.

## Differences vs dev compose

| Aspect | Dev (`docker-compose.yml`) | Prod (`docker-compose.prod.yml`) |
|---|---|---|
| Dev-only services | includes `kafka-ui`, `llama-server` | excluded |
| Frontend build | `pnpm dev`, HMR, bind-mounts | `target: production`, standalone Next server, no bind-mounts |
| Frontend public env | runtime | baked in at **build time** via Docker `ARG`/`ENV` (`frontend/Dockerfile:28-31`) — `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WS_URL` |
| Config source | `.env` | `.env-prod` (`env_file` on every service) |
| Backend image builds | each service builds independently | **only `db-init` builds** (see below) |
| `telegram-bot` worker | present | **present since samaradorlik-qdt.3** — was missing (see below) |
| Network | external `hokimiyat_network`, nginx fixed IP `172.21.0.100` | default bridge, **no fixed IP, no named network** (see warning) |
| nginx port | 80/443 | host `82`/443 (`docker-compose.prod.yml:235`) |

## `telegram-bot` was missing from prod (samaradorlik-qdt.3)

> [!warning] Symptom: linking silently never completes in prod
> The link screen issued a valid `t.me/<Bot>?start=<token>` deeplink and sat on
> "kutilmoqda" forever. Nothing was broken in the API or the UI — the long-poll
> worker that consumes the bot's `/start` payload simply **was not deployed**.
> `docker-compose.prod.yml` had zero `telegram` references, and unlike
> `stt-worker` (excluded on purpose, see above) this was an oversight, not a
> deliberate cut.

Fixed by adding the service, following the prod convention (`image:` + `env_file:`, no `build:`) rather than dev's inline env block:

```yaml
telegram-bot:
  image: hokimiyat_backend:prod
  container_name: hokimiyat_telegram_bot
  restart: unless-stopped
  env_file: .env-prod
  depends_on:
    - postgres
  command: python scripts/run_telegram_bot.py
```

No inbound port and no nginx route — the worker dials **out** to `api.telegram.org`. It needs `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` and `TELEGRAM_POLL_TIMEOUT`, all already present in `.env-prod`; with the token unset it logs an error and exits. See [[Telegram Account Linking — Phase 1 Status]].

## Single-build image sharing (97fb523)

`db-init` is now the only backend service with a `build:` stanza; `api`, `celery-worker`, `finalize-worker`, `ai-analysis-worker`, `ai-task-agent-worker`, `celery-beat` all reference `image: hokimiyat_backend:prod` only, reusing the image `db-init` builds. Comment in the compose file:

```yaml
# One-shot: migrations + seed initial admin, then exits.
# OWNS the backend image build — every other backend service reuses this tag
# (`image:` only, no `build:`) so the image is built exactly once, not 6x.
db-init:
```
(`docker-compose.prod.yml:110-113`)

> [!warning] Build-order dependency is implicit
> `--build` triggers Compose to build every service with a `build:` key, but only `db-init` has one now. If `db-init`'s build fails or is skipped, the other six services fall back to silently reusing whatever `hokimiyat_backend:prod` image tag already exists locally (or fail if none exists) — there's no explicit `depends_on` forcing build order relative to image availability. Compose builds are not inherently ordered by `depends_on` (that only gates container *start*, not *build*). Verify `docker compose build db-init` (or a full `--build` from clean) before relying on this on a fresh host.

## Network changes — three commits, net result: no isolation

Three same-day commits changed networking, ending in a different place than any of them individually intended:

1. **120cefa** ("net config") — renamed the external network from `hokimiyat_network` to `kotibiyat_network`, still `external: true`.
2. **3545f85** ("network excluded") — commented out *both* the top-level `networks:` block and nginx's `ipv4_address: 172.21.0.100` assignment.
3. **fe06459** ("healthcheck remove from prod compose") — left the network block commented out (no further change there), removed `next-app` and `nginx` healthchecks.

Current end state (`docker-compose.prod.yml:257-259`):

```yaml
# networks:
#   default:
#     name: kotibiyat_network
```

> [!note] Prod uses implicit default bridge — intentional for this host
> With the `networks:` block commented out, Compose creates an implicit default bridge network per-project instead of joining the `hokimiyat_network`/`kotibiyat_network` used by dev, and `nginx`'s `172.21.0.100` fixed IP is dropped. This is a deliberate simplification for the temporary prod deploy, not leftover scaffolding. The fixed-IP/named-network topology still applies to **dev** (`docker-compose.yml`) per [[Audio System — Docker Services]] and `overview/Infrastructure.md` — those docs describe the dev source of truth and remain correct there.

## Healthchecks — two removed

**7102e4f** ("fix") first loosened `next-app`'s healthcheck (`interval: 10s→110s`, `timeout: 5s→15s`) before...

**fe06459** ("healthcheck remove from prod compose") commented out both:
- `next-app` healthcheck entirely (`docker-compose.prod.yml:218-223`, commented)
- `nginx` healthcheck entirely (`docker-compose.prod.yml:241-245`, commented)

**640394b** ("fix 2 - prod compose") then commented out `nginx`'s `depends_on.next-app.condition: service_healthy` (`docker-compose.prod.yml:232-233`) — necessary follow-up, since `next-app` no longer reports a health status for Compose to gate on.

> [!note] What's left
> `nginx` still gates on `api: condition: service_healthy` (api's healthcheck — `curl -f http://localhost:8000/health` — is untouched). `postgres`, `redis`, `zookeeper`, `kafka`, `minio`, `api` all retain healthchecks; only `next-app` and `nginx` lost theirs.

Net effect: `nginx` now starts as soon as `api` is healthy, without waiting for `next-app` to be ready or verifying its own `/health` endpoint responds.

> [!success] Healthchecks removed to save server resources — intentional
> The `next-app` and `nginx` healthchecks (and the dependent `depends_on: service_healthy` gate) were removed because the **prod server has a resource constraint** — the periodic healthcheck probes added load the host couldn't spare. This is a deliberate tradeoff for the temporary prod deploy, not a workaround for a flaky check. Healthchecks remain in place in **dev** (`docker-compose.yml`), which is the source of truth; do not remove them there.

## nginx routing (prod-specific)

`nginx/nginx.prod.conf` differs from dev nginx in one respect: no HMR websocket passthrough for the frontend dev server (not needed — prod frontend is a standalone Next server). Notable routes:

| Path | Target | Notes |
|---|---|---|
| `/api/v1/virtual-office/sessions/audio`, `/document` | `api` | `client_max_body_size 30M`, `proxy_read_timeout 300s` — long-running Gemini STT+LLM calls |
| `/api/v1/initiative/` | `api` | `client_max_body_size 512M`, `proxy_read_timeout 5400s` (1.5h) — large video uploads |
| `/api/v1/auth/login` | `api` | stricter rate limit (`5r/m` vs `100r/m` general API) |
| `/ws/` | `api` | WebSocket upgrade, `proxy_read_timeout 3600s` |
| `/files/` | `minio:9000` | file uploads/downloads, `client_max_body_size 50M` |
| `/` | `next-app` | catch-all frontend |

## Frontend build args (d91673b)

`NEXT_PUBLIC_*` vars are inlined into the client JS bundle at **build** time by Next.js — setting them at container runtime has no effect on already-built pages. `frontend/Dockerfile` now accepts them as build `ARG`s:

```dockerfile
ARG NEXT_PUBLIC_API_URL=/api/v1
ARG NEXT_PUBLIC_WS_URL=/ws
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
ENV NEXT_PUBLIC_WS_URL=${NEXT_PUBLIC_WS_URL}
```
(`frontend/Dockerfile:28-31`)

`docker-compose.prod.yml`'s `next-app.build.args` passes them through from `.env-prod` (defaulting to `/api/v1` and `/ws` — i.e. same-origin, nginx-proxied paths).

## Related

- [[Audio System — Docker Services]] — dev-only audio worker services (`stt-worker`, `llama-server`) not present in this prod compose
- [[Virtual Office — Async Flow & STT Optimization]] — the VO async pipeline that the `/api/v1/virtual-office/sessions/*` nginx routes above serve
