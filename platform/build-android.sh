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
[[ -x ./gradlew ]]      || die "missing executable ./gradlew (run 'gradle wrapper' once)"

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
./gradlew :app:assembleRelease \
  --console=plain \
  -PapiBaseUrl="$PLATFORM_API_URL" \
  -PwsBaseUrl="$PLATFORM_WS_URL" \
  2>&1 | tee "$LOG"
STATUS=${PIPESTATUS[0]}
set -e

# ---------- result ----------
APK="app/build/outputs/apk/release/app-release.apk"
if [[ $STATUS -eq 0 && -f "$APK" ]]; then
  SIZE="$(du -h "$APK" | awk '{print $1}')"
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
