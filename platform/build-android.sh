#!/usr/bin/env bash
# Build native Android release APK from ./platform.
# Mirrors mobile/build-android.sh (LAN IP detect, --host TLS, env precedence)
# but skips Expo prebuild — this tree is plain Kotlin/Gradle.
#
# Usage:
#   ./build-android.sh                          # auto-detect LAN IP, incremental
#   ./build-android.sh --clean                  # wipe build/ + project gradle cache
#   ./build-android.sh --ip 10.0.0.5            # LAN IP (http/ws, no TLS)
#   ./build-android.sh --host example.com       # public host (https/wss, TLS)
#   ./build-android.sh --api  https://h/api/v1/ # override API URL directly
#   ./build-android.sh --ws   wss://h/ws        # override WS URL directly
#   PLATFORM_API_URL=... PLATFORM_WS_URL=... ./build-android.sh
#
# Tracks: projects-yjc.14 (P13).

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
cd "$SCRIPT_DIR"

# ---------- config ----------
JDK_HOME="${JDK_HOME:-$HOME/.local/opt/jdk17}"
SDK_HOME="${SDK_HOME:-$HOME/.local/opt/android-sdk}"

# Gradle version pinned to AGP 8.7.x compat (see libs.versions.toml).
# Used only when ./gradlew is missing — bootstrap fetches this distribution
# once, generates the wrapper, then exits the bootstrap path.
WRAPPER_GRADLE_VERSION="${WRAPPER_GRADLE_VERSION:-8.11.1}"

CLEAN=0
IP_OVERRIDE=""
HOST_OVERRIDE=""
API_OVERRIDE=""
WS_OVERRIDE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --clean)    CLEAN=1; shift ;;
    --ip)       IP_OVERRIDE="$2"; shift 2 ;;
    --host)     HOST_OVERRIDE="$2"; shift 2 ;;
    --api)      API_OVERRIDE="$2"; shift 2 ;;
    --ws)       WS_OVERRIDE="$2"; shift 2 ;;
    -h|--help)
      sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

# strip any scheme the user pasted into --host
HOST_OVERRIDE="${HOST_OVERRIDE#http://}"
HOST_OVERRIDE="${HOST_OVERRIDE#https://}"
HOST_OVERRIDE="${HOST_OVERRIDE%/}"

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

# ---------- arg validation ----------
if [[ -n "$HOST_OVERRIDE" && -n "$IP_OVERRIDE" ]]; then
  die "--host and --ip are mutually exclusive"
fi

# ---------- preflight ----------
[[ -d "$JDK_HOME" ]]    || die "JDK17 missing at $JDK_HOME (override with JDK_HOME=...)"
[[ -d "$SDK_HOME" ]]    || die "Android SDK missing at $SDK_HOME (override with SDK_HOME=...)"
[[ -f settings.gradle.kts ]] || die "run from ./platform (no settings.gradle.kts here)"

# Gradle wrapper bootstrap (one-shot). Runs only when ./gradlew is absent.
#
# Resolution order:
#   1. Local cache hit at ~/.gradle/caches/wrapper/dists/gradle-${ver}-bin —
#      reuse a previously-downloaded distribution, no network.
#   2. Mirror chain — find the FIRST mirror that serves the .zip with a
#      plausible size, then independently locate the matching .sha256 on any
#      reachable mirror (canonical mirrors publish it; CDN mirrors often do
#      not).
#   3. Checksum decision: prefer a real .sha256 fetched in step 2; fall back
#      to WRAPPER_GRADLE_SHA256 if the user pins one; last resort, allow
#      WRAPPER_INSECURE=1 to skip verification (HTTPS still applies).
#
# Override mirror order via GRADLE_MIRRORS='url1 url2 ...' (space-separated
# base URLs, no trailing slash). Idempotent: later runs short-circuit on
# ./gradlew and skip everything below.
GRADLE_MIRRORS_DEFAULT=(
  "https://services.gradle.org/distributions"
  "https://downloads.gradle-dn.com/distributions"
  "https://downloads.gradle.org/distributions"
  "https://mirrors.cloud.tencent.com/gradle"
  "https://mirrors.tuna.tsinghua.edu.cn/gradle/distributions"
)

bootstrap_wrapper() {
  command -v curl      >/dev/null || die "curl required to bootstrap gradle wrapper"
  command -v unzip     >/dev/null || die "unzip required to bootstrap gradle wrapper"
  command -v sha256sum >/dev/null || die "sha256sum required to bootstrap gradle wrapper"

  local ver="$WRAPPER_GRADLE_VERSION"
  local tmp zip sum gradle_bin=""
  tmp="$(mktemp -d -t gradle-bootstrap.XXXXXX)"
  zip="$tmp/gradle.zip"
  sum="$tmp/gradle.zip.sha256"

  # 1) reuse cached distribution if present (set by any prior gradle wrapper run).
  local cache_root="$HOME/.gradle/caches/wrapper/dists/gradle-${ver}-bin"
  if [[ -d "$cache_root" ]]; then
    local cached
    cached="$(find "$cache_root" -maxdepth 4 -type f \
                -path "*/gradle-${ver}/bin/gradle" 2>/dev/null | head -n1)"
    if [[ -n "$cached" && -x "$cached" ]]; then
      say "bootstrap reusing cached gradle ${ver} → $cached"
      gradle_bin="$cached"
    fi
  fi

  if [[ -z "$gradle_bin" ]]; then
    local mirrors=()
    if [[ -n "${GRADLE_MIRRORS:-}" ]]; then
      read -r -a mirrors <<<"$GRADLE_MIRRORS"
    else
      mirrors=("${GRADLE_MIRRORS_DEFAULT[@]}")
    fi

    # 2a) zip from any reachable mirror. Treat <10MB responses as fake-200
    # (HTML index pages, redirect bodies, throttling).
    local m url got_zip=""
    for m in "${mirrors[@]}"; do
      url="${m%/}/gradle-${ver}-bin.zip"
      say "bootstrap dist try ${m}"
      if curl -fsSL --connect-timeout 8 --max-time 600 "$url" -o "$zip"; then
        local zsize; zsize="$(wc -c <"$zip" 2>/dev/null || echo 0)"
        if [[ "$zsize" -gt 10000000 ]]; then
          got_zip="${m%/}"; break
        fi
        warn "dist from ${m} too small (${zsize}B), trying next"
      else
        warn "dist fetch failed at ${m}"
      fi
      rm -f "$zip"
    done
    if [[ -z "$got_zip" ]]; then
      rm -rf "$tmp"
      die "all gradle mirrors unreachable for gradle-${ver}-bin.zip; set GRADLE_MIRRORS='url1 url2 ...' or pre-seed ~/.gradle/caches/wrapper/dists/gradle-${ver}-bin/<hash>/gradle-${ver}/"
    fi

    # 2b) sha256 — independent search. CDN mirrors (e.g. Tencent) host the
    # zip but no sibling .sha256, so we ask each mirror in turn rather than
    # tying the checksum to the binary's source.
    local sm sum_src="" raw=""
    for sm in "${mirrors[@]}"; do
      if curl -fsSL --connect-timeout 5 --max-time 30 \
          "${sm%/}/gradle-${ver}-bin.zip.sha256" -o "$sum" 2>/dev/null; then
        raw="$(tr -d '[:space:]' <"$sum")"
        if [[ "$raw" =~ ^[0-9a-fA-F]{64}$ ]]; then
          sum_src="${sm%/}"; break
        fi
      fi
    done

    # 3) checksum decision.
    if [[ -n "$sum_src" ]]; then
      printf '%s  %s\n' "$raw" "$zip" | sha256sum -c --status \
        || { rm -rf "$tmp"; die "checksum mismatch — zip from ${got_zip}, sum from ${sum_src}"; }
      ok "checksum verified (zip: ${got_zip}, sum: ${sum_src})"
    elif [[ -n "${WRAPPER_GRADLE_SHA256:-}" ]]; then
      printf '%s  %s\n' "$WRAPPER_GRADLE_SHA256" "$zip" | sha256sum -c --status \
        || { rm -rf "$tmp"; die "checksum mismatch against WRAPPER_GRADLE_SHA256"; }
      ok "checksum verified (zip: ${got_zip}, sum: WRAPPER_GRADLE_SHA256)"
    elif [[ "${WRAPPER_INSECURE:-0}" = "1" ]]; then
      warn "no .sha256 reachable on any mirror — proceeding without checksum (WRAPPER_INSECURE=1, zip: ${got_zip})"
    else
      rm -rf "$tmp"
      die "no .sha256 reachable for gradle-${ver}-bin.zip. Resolve by one of:
  • WRAPPER_GRADLE_SHA256=<hex>  (canonical sum from gradle.org/release-checksums)
  • WRAPPER_INSECURE=1            (trust HTTPS mirror, zip from ${got_zip})
  • GRADLE_MIRRORS='url ...'      (point at a mirror that publishes .sha256)"
    fi

    unzip -q "$zip" -d "$tmp" || { rm -rf "$tmp"; die "unzip failed"; }
    gradle_bin="$tmp/gradle-${ver}/bin/gradle"
  fi

  # JAVA_HOME must be on PATH for `gradle wrapper`; the main env block below
  # exports it too, but the bootstrap runs first.
  PATH="$JDK_HOME/bin:$PATH" JAVA_HOME="$JDK_HOME" \
    "$gradle_bin" --quiet --no-daemon \
    -p "$SCRIPT_DIR" wrapper \
    --gradle-version "$ver" --distribution-type bin \
    || { rm -rf "$tmp"; die "gradle wrapper task failed"; }

  rm -rf "$tmp"
  [[ -x ./gradlew ]] || die "gradlew still missing after bootstrap"
  ok "wrapper installed (gradle ${ver})"
}

[[ -x ./gradlew ]] || bootstrap_wrapper

# LAN IP detect — mirrors mobile/build-android.sh.
detect_lan_ip() {
  ip -4 -o addr show scope global 2>/dev/null \
    | awk '{print $2" "$4}' \
    | grep -viE '^(docker|br-|veth|virbr|tun|tap)' \
    | awk '{print $2}' \
    | cut -d/ -f1 \
    | grep -vE '^(127\.|172\.(1[6-9]|2[0-9]|3[0-1])\.)' \
    | head -n1
}

resolve_lan_ip() {
  if [[ -n "$IP_OVERRIDE" ]]; then echo "$IP_OVERRIDE"; return; fi
  detect_lan_ip || true
}

# Precedence per var:  --api/--ws > --host (TLS) > env > --ip/LAN-auto (no TLS).
# API:
if [[ -n "$API_OVERRIDE" ]]; then
  PLATFORM_API_URL="$API_OVERRIDE"
  say "PLATFORM_API_URL=$PLATFORM_API_URL (from --api)"
elif [[ -n "$HOST_OVERRIDE" ]]; then
  PLATFORM_API_URL="https://${HOST_OVERRIDE}/api/v1/"
  say "PLATFORM_API_URL=$PLATFORM_API_URL (from --host)"
elif [[ -n "${PLATFORM_API_URL:-}" ]]; then
  say "PLATFORM_API_URL=$PLATFORM_API_URL (from env)"
else
  LAN_IP="${LAN_IP:-$(resolve_lan_ip)}"
  [[ -n "${LAN_IP:-}" ]] || die "could not detect LAN IP; pass --ip / --host / --api, or set PLATFORM_API_URL"
  PLATFORM_API_URL="http://${LAN_IP}/api/v1/"
  say "PLATFORM_API_URL=$PLATFORM_API_URL"
fi

# WS:
if [[ -n "$WS_OVERRIDE" ]]; then
  PLATFORM_WS_URL="$WS_OVERRIDE"
  say "PLATFORM_WS_URL=$PLATFORM_WS_URL (from --ws)"
elif [[ -n "$HOST_OVERRIDE" ]]; then
  PLATFORM_WS_URL="wss://${HOST_OVERRIDE}/ws"
  say "PLATFORM_WS_URL=$PLATFORM_WS_URL (from --host)"
elif [[ -n "${PLATFORM_WS_URL:-}" ]]; then
  say "PLATFORM_WS_URL=$PLATFORM_WS_URL (from env)"
else
  LAN_IP="${LAN_IP:-$(resolve_lan_ip)}"
  [[ -n "${LAN_IP:-}" ]] || die "could not detect LAN IP; pass --ip / --host / --ws, or set PLATFORM_WS_URL"
  PLATFORM_WS_URL="ws://${LAN_IP}/ws"
  say "PLATFORM_WS_URL=$PLATFORM_WS_URL"
fi

# ---------- env ----------
export JAVA_HOME="$JDK_HOME"
export ANDROID_HOME="$SDK_HOME"
export ANDROID_SDK_ROOT="$SDK_HOME"
export PATH="$JAVA_HOME/bin:$PATH"

# ---------- clean ----------
if [[ $CLEAN -eq 1 ]]; then
  say "wiping build outputs + project-scoped Gradle caches"
  # project build dirs
  rm -rf build app/build
  find . -type d -name build -prune -exec rm -rf {} +
  rm -rf .gradle
  # project-scoped entries in the user-level build cache (NOT a global wipe)
  if [[ -d "$HOME/.gradle/caches/build-cache-1" ]]; then
    PROJECT_TAG="$(printf '%s' "$SCRIPT_DIR" | sha1sum | awk '{print $1}')"
    find "$HOME/.gradle/caches/build-cache-1" -maxdepth 1 -type f \
      -name "*${PROJECT_TAG:0:8}*" -delete 2>/dev/null || true
  fi
  ok "clean done"
fi

# ---------- gradle ----------
LOG="$(mktemp -t platform-android-build.XXXXXX.log)"
say "gradle :app:assembleRelease → $LOG"
set +e
# Sentry — DSN flows in as a Gradle property; auth token / org / project stay
# as env vars (the Sentry plugin reads them directly when uploading mapping).
SENTRY_DSN_VALUE="${SENTRY_DSN:-}"
[[ -n "$SENTRY_DSN_VALUE" ]] && say "SENTRY_DSN set (mapping upload: $([[ -n "${SENTRY_AUTH_TOKEN:-}" ]] && echo on || echo off))"

./gradlew :app:assembleRelease \
  --console=plain \
  -PapiBaseUrl="$PLATFORM_API_URL" \
  -PwsBaseUrl="$PLATFORM_WS_URL" \
  -PsentryDsn="$SENTRY_DSN_VALUE" \
  2>&1 | tee "$LOG"
STATUS=${PIPESTATUS[0]}
set -e

# ---------- result ----------
# Signed APK preferred; fall back to unsigned (no release keystore configured).
APK_DIR="app/build/outputs/apk/release"
APK=""
for cand in "$APK_DIR/app-release.apk" "$APK_DIR/app-release-unsigned.apk"; do
  [[ -f "$cand" ]] && { APK="$cand"; break; }
done
if [[ $STATUS -eq 0 && -n "$APK" ]]; then
  SIZE="$(du -h "$APK" | awk '{print $1}')"
  if [[ "$APK" == *-unsigned.apk ]]; then
    warn "release APK is unsigned (no release.keystore configured)"
  fi
  ok "build succeeded: $SCRIPT_DIR/$APK ($SIZE)"
  exit 0
fi

# failure: extract readable error summary
printf "\n%s==== BUILD FAILED ====%s\n" "$BOLD$R" "$N" >&2

# 1) the "FAILED" task line
FAILED_TASK="$(grep -E '^> Task .* FAILED$' "$LOG" | tail -n1 || true)"
[[ -n "$FAILED_TASK" ]] && printf "%sFailed task:%s %s\n" "$BOLD" "$N" "$FAILED_TASK" >&2

# 2) the "What went wrong" block
printf "\n%s--- what went wrong ---%s\n" "$BOLD" "$N" >&2
awk '
  /^\* What went wrong:/ { inblock=1; print; next }
  inblock && /^\* Try:/  { exit }
  inblock                { print }
' "$LOG" >&2

# 3) distinct error lines
ERRORS="$(grep -E '(error:|\bERROR\b|FAILURE:|Exception:)' "$LOG" \
          | grep -vE 'warning:|^> Task' \
          | sort -u)"
if [[ -n "$ERRORS" ]]; then
  printf "\n%s--- error lines ---%s\n" "$BOLD" "$N" >&2
  printf "%s\n" "$ERRORS" >&2
fi

# 4) hints for known footguns
printf "\n%s--- hints ---%s\n" "$BOLD" "$N" >&2
if grep -qiE "keystore .* (not found|missing|no such)" "$LOG" \
   || grep -q "Failed to read key" "$LOG" \
   || grep -q "release.keystore" "$LOG"; then
  cat >&2 <<'EOF'
• release keystore missing → drop your .jks at ./app/release.keystore
  and add release.keystore.properties (storeFile/storePassword/keyAlias/keyPassword).
EOF
fi
if grep -qiE "ndk (.*not installed|version .* not found)" "$LOG"; then
  cat >&2 <<EOF
• NDK mismatch → install matching NDK under \$ANDROID_SDK_ROOT/ndk/.
  Installed: $(ls "$SDK_HOME/ndk" 2>/dev/null | tr '\n' ' ')
EOF
fi
if grep -qE "R8: |com\.android\.tools\.r8\.|Missing class " "$LOG"; then
  cat >&2 <<'EOF'
• R8 shrink/obfuscate failure → add a -keep rule to ./app/proguard-rules.pro
  for the missing class, or set isMinifyEnabled=false to confirm the cause.
EOF
fi
if grep -qE "ksp|KSP|symbol-processing" "$LOG" \
   && grep -qE "error:|FAILED" "$LOG"; then
  cat >&2 <<'EOF'
• KSP processor failure → run with --rerun-tasks --info to see the offending
  symbol; common causes are stale build/ caches or annotation arg mismatches.
EOF
fi
if grep -q "SDK location not found" "$LOG"; then
  cat >&2 <<'EOF'
• ANDROID_SDK_ROOT not seen by Gradle → re-run with SDK_HOME set, or write
  ./local.properties:  sdk.dir=/path/to/android-sdk
EOF
fi

printf "\nfull log: %s\n" "$LOG" >&2
exit "$STATUS"
