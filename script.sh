#!/usr/bin/env bash
# Backend/frontend orchestrator — mirrors pattern of mobile/build-android.sh.
# Prints filtered, readable Docker/compose errors on failure.
#
# Usage:
#   ./script.sh <service> <mode> [flags]
#
#   service:  backend | frontend | all
#   mode:     --dev     → compose up -d (hot reload)
#             --build   → compose build (no start)
#             --deploy  → compose build --no-cache + up -d --force-recreate
#             --down    → compose down <service>
#             --logs    → compose logs -f <service>
#             --restart → compose restart <service>
#
# Flags:
#   --host <host>      value for NEXT_PUBLIC_API_URL base (default: xn--nv8h.uz)
#   --no-cache         pass to docker build
#   --pull             pull base images before build
#   --registry <url>   override npm registry (fix ECONNREFUSED)
#   --follow           follow logs after --dev/--deploy
#   --profile <name>   extra compose profile (e.g. dev → kafka-ui)
#
# Examples:
#   ./script.sh frontend --dev
#   ./script.sh backend --deploy --no-cache
#   ./script.sh all --dev --follow
#   ./script.sh frontend --build --registry https://registry.npmmirror.com

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
cd "$SCRIPT_DIR"

# ---------- colors ----------
if [[ -t 1 ]]; then
  R=$'\e[31m'; G=$'\e[32m'; Y=$'\e[33m'; B=$'\e[34m'; BOLD=$'\e[1m'; N=$'\e[0m'
else
  R=""; G=""; Y=""; B=""; BOLD=""; N=""
fi
say()  { printf "%s==>%s %s\n" "$B" "$N" "$*"; }
warn() { printf "%s!!%s %s\n" "$Y" "$N" "$*" >&2; }
die()  { printf "%sXX%s %s\n" "$R" "$N" "$*" >&2; exit 1; }
ok()   { printf "%sok%s %s\n" "$G" "$N" "$*"; }

# ---------- parse ----------
SERVICE=""
MODE=""
NO_CACHE=0
PULL=0
FOLLOW=0
REGISTRY=""
HOST_OVERRIDE=""
PROFILE=""

set_mode() { [[ -z "$MODE" ]] || die "modes are mutually exclusive (had $MODE, got $1)"; MODE="$1"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    backend|frontend|all) [[ -z "$SERVICE" ]] || die "service already set"; SERVICE="$1"; shift ;;
    --dev)      set_mode dev;     shift ;;
    --build)    set_mode build;   shift ;;
    --deploy)   set_mode deploy;  shift ;;
    --down)     set_mode down;    shift ;;
    --logs)     set_mode logs;    shift ;;
    --restart)  set_mode restart; shift ;;
    --no-cache) NO_CACHE=1; shift ;;
    --pull)     PULL=1; shift ;;
    --follow)   FOLLOW=1; shift ;;
    --registry) REGISTRY="$2"; shift 2 ;;
    --host)     HOST_OVERRIDE="$2"; shift 2 ;;
    --profile)  PROFILE="$2"; shift 2 ;;
    -h|--help)  sed -n '2,28p' "$0"; exit 0 ;;
    *) die "unknown arg: $1 (try --help)" ;;
  esac
done

[[ -n "$SERVICE" ]] || die "service required: backend | frontend | all"
[[ -n "$MODE"    ]] || die "mode required: --dev | --build | --deploy | --down | --logs | --restart"

# ---------- preflight ----------
command -v docker >/dev/null || die "docker not on PATH"
docker info >/dev/null 2>&1 || die "docker daemon not reachable (is the service running? is user in docker group?)"
docker compose version >/dev/null 2>&1 || die "'docker compose' (v2) plugin missing"
[[ -f docker-compose.yml ]] || die "docker-compose.yml missing at $SCRIPT_DIR"

# map logical service → compose services
case "$SERVICE" in
  backend)  SVCS=(api celery-worker celery-beat) ;;
  frontend) SVCS=(next-app) ;;
  all)      SVCS=() ;;  # empty → compose acts on everything
esac

# ---------- env ----------
if [[ -n "$HOST_OVERRIDE" ]]; then
  HOST_OVERRIDE="${HOST_OVERRIDE#http://}"
  HOST_OVERRIDE="${HOST_OVERRIDE#https://}"
  HOST_OVERRIDE="${HOST_OVERRIDE%/}"
  export EXPO_PUBLIC_API_URL="$HOST_OVERRIDE"   # compose interpolates ${EXPO_PUBLIC_API_URL} into NEXT_PUBLIC_*
  say "host → $EXPO_PUBLIC_API_URL"
fi

# ---------- compose args ----------
COMPOSE_BASE=(docker compose)
[[ -n "$PROFILE" ]] && COMPOSE_BASE+=(--profile "$PROFILE")

BUILD_ARGS=()
[[ $NO_CACHE -eq 1 ]] && BUILD_ARGS+=(--no-cache)
[[ $PULL -eq 1 ]] && BUILD_ARGS+=(--pull)

# pnpm registry override: emit a temporary .npmrc mounted into build via build arg
# Simplest approach: pre-write frontend/.npmrc.build and COPY through Dockerfile — but we can't
# edit the Dockerfile here. Use `docker build --build-arg` requires Dockerfile support.
# Fallback: pre-resolve at host by setting registry in root .npmrc and warning user to rebuild.
if [[ -n "$REGISTRY" ]]; then
  say "setting npm registry → $REGISTRY (writing .npmrc at repo root)"
  if [[ -f .npmrc ]]; then cp .npmrc .npmrc.bak.$$; fi
  {
    [[ -f .npmrc.bak.$$ ]] && grep -v '^registry=' .npmrc.bak.$$ || true
    echo "registry=$REGISTRY"
  } > .npmrc
  cleanup_npmrc() { [[ -f .npmrc.bak.$$ ]] && mv .npmrc.bak.$$ .npmrc || rm -f .npmrc; }
  trap cleanup_npmrc EXIT
fi

# ---------- known-footgun probe ----------
probe_registry() {
  local url="${REGISTRY:-https://registry.npmjs.org}"
  say "probing registry reachability: $url"
  if ! curl -fsSL --max-time 8 "$url" >/dev/null 2>&1; then
    warn "host cannot reach $url — docker build will also fail (ECONNREFUSED)."
    warn "fixes: (1) check network/VPN  (2) --registry https://registry.npmmirror.com  (3) configure docker daemon DNS"
  fi
}

# ---------- run mode ----------
LOG="$(mktemp -t compose-${SERVICE}-${MODE}.XXXXXX.log)"
run_compose() {
  say "$*  → $LOG"
  set +e
  "$@" 2>&1 | tee "$LOG"
  STATUS=${PIPESTATUS[0]}
  set -e
}

case "$MODE" in
  build|deploy)
    probe_registry
    run_compose "${COMPOSE_BASE[@]}" build "${BUILD_ARGS[@]}" "${SVCS[@]}"
    ;;
  dev)
    run_compose "${COMPOSE_BASE[@]}" up -d --build "${SVCS[@]}"
    ;;
  down)
    run_compose "${COMPOSE_BASE[@]}" down "${SVCS[@]}"
    ;;
  logs)
    exec "${COMPOSE_BASE[@]}" logs -f --tail=200 "${SVCS[@]}"
    ;;
  restart)
    run_compose "${COMPOSE_BASE[@]}" restart "${SVCS[@]}"
    ;;
esac

# deploy = build then up with recreate
if [[ "$MODE" == "deploy" && ${STATUS:-0} -eq 0 ]]; then
  run_compose "${COMPOSE_BASE[@]}" up -d --force-recreate "${SVCS[@]}"
fi

# ---------- success ----------
if [[ ${STATUS:-0} -eq 0 ]]; then
  ok "$MODE succeeded for $SERVICE"
  if [[ "$MODE" == "dev" || "$MODE" == "deploy" ]]; then
    "${COMPOSE_BASE[@]}" ps "${SVCS[@]}" || true
    if [[ $FOLLOW -eq 1 ]]; then
      say "following logs (Ctrl-C to exit; containers keep running)"
      exec "${COMPOSE_BASE[@]}" logs -f --tail=100 "${SVCS[@]}"
    fi
  fi
  exit 0
fi

# ---------- failure: readable diagnostic ----------
printf "\n%s==== %s FAILED (%s) ====%s\n" "$BOLD$R" "$MODE" "$SERVICE" "$N" >&2

# 1) final error line (docker prints "ERROR:" or "failed to solve:")
FINAL_ERR="$(grep -E '^(ERROR:|failed to solve:|Error response from daemon)' "$LOG" | tail -n3 || true)"
if [[ -n "$FINAL_ERR" ]]; then
  printf "%sfinal error:%s\n%s\n" "$BOLD" "$N" "$FINAL_ERR" >&2
fi

# 2) which build step failed
FAILED_STEP="$(grep -E '^ > \[.*\] RUN |> \[[a-z0-9_-]+ +[0-9]+/[0-9]+\] ' "$LOG" | tail -n2 || true)"
[[ -n "$FAILED_STEP" ]] && printf "\n%sfailed step:%s\n%s\n" "$BOLD" "$N" "$FAILED_STEP" >&2

# 3) distinct error lines (skip warnings/noise)
ERRS="$(grep -aE '(ERROR|FetchError|ECONNREFUSED|ENOTFOUND|ETIMEDOUT|EACCES|ERR_PNPM|error:|Error:|unauthorized|no space left|Cannot find module)' "$LOG" \
         | grep -av 'WARN' \
         | sort -u | head -n40)"
if [[ -n "$ERRS" ]]; then
  printf "\n%serror lines:%s\n%s\n" "$BOLD" "$N" "$ERRS" >&2
fi

# 4) targeted hints
printf "\n%shints:%s\n" "$BOLD" "$N" >&2

if grep -qE 'ECONNREFUSED|ENOTFOUND|FetchError.*registry\.npmjs\.org' "$LOG"; then
  cat >&2 <<EOF
• Network: build cannot reach registry.npmjs.org.
  - verify host: curl -I https://registry.npmjs.org
  - try mirror: ./script.sh $SERVICE --$MODE --registry https://registry.npmmirror.com
  - docker DNS: add {"dns":["1.1.1.1","8.8.8.8"]} to /etc/docker/daemon.json and restart docker
EOF
fi

if grep -qE 'ERR_PNPM_OUTDATED_LOCKFILE|frozen-lockfile.*cannot' "$LOG"; then
  cat >&2 <<EOF
• pnpm-lock.yaml out of sync with package.json. Run on host:
    pnpm install
  then commit pnpm-lock.yaml and retry.
EOF
fi

if grep -qE 'EACCES.*node_modules|EPERM.*node_modules' "$LOG"; then
  cat >&2 <<EOF
• Host node_modules mountpoint is root-owned (docker named-volume).
  Stop the container first, remove mountpoint, re-install:
    docker stop hokimiyat_frontend
    rmdir frontend/node_modules 2>/dev/null
    pnpm install
EOF
fi

if grep -qE 'no space left on device|disk quota exceeded' "$LOG"; then
  cat >&2 <<EOF
• Disk full. Clean docker: docker system prune -af --volumes
EOF
fi

if grep -qE 'permission denied while trying to connect to the Docker daemon socket' "$LOG"; then
  cat >&2 <<EOF
• Docker permission: add user to docker group → sudo usermod -aG docker \$USER && newgrp docker
EOF
fi

if grep -qE 'pull access denied|manifest .* not found|Error response from daemon.*pull' "$LOG"; then
  cat >&2 <<EOF
• Image pull failed. Check docker login / image name / tag.
EOF
fi

printf "\nfull log: %s\n" "$LOG" >&2
exit "${STATUS:-1}"
