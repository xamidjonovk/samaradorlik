#!/usr/bin/env bash
# Build Android release APK from mobile/.
# Handles: Expo prebuild + ndkVersion override + splash placeholder + LAN IP detect.
# Prints filtered, readable errors on failure.
#
# Usage:
#   ./build-android.sh                          # auto-detect LAN IP, incremental
#   ./build-android.sh --clean                  # wipe android/ first
#   ./build-android.sh --ip 10.0.0.5            # LAN IP (http/ws, no TLS)
#   ./build-android.sh --host example.com       # public host (https/wss, TLS)
#   ./build-android.sh --api  https://h/api/v1  # override API URL directly
#   ./build-android.sh --ws   wss://h/ws        # override WS URL directly
#   EXPO_PUBLIC_API_URL=... EXPO_PUBLIC_WS_URL=... ./build-android.sh

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
cd "$SCRIPT_DIR"

# ---------- config ----------
JDK_HOME="${JDK_HOME:-$HOME/.local/opt/jdk17}"
SDK_HOME="${SDK_HOME:-$HOME/.local/opt/android-sdk}"
NDK_VERSION="${NDK_VERSION:-29.0.14206865}"
SPLASH_IMAGE_REL="src/assets/splash-logo.png"
PLACEHOLDER_BG_HEX="#0f172a"  # must match app.json expo-splash-screen.backgroundColor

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
      sed -n '2,13p' "$0"; exit 0 ;;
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
[[ -d "$JDK_HOME" ]]  || die "JDK17 missing at $JDK_HOME (see memory: mobile-apk-build-recipe)"
[[ -d "$SDK_HOME" ]]  || die "Android SDK missing at $SDK_HOME"
[[ -f package.json ]] || die "run from mobile/ (no package.json here)"

command -v node >/dev/null || die "node not on PATH"
command -v pnpm >/dev/null || warn "pnpm not on PATH (expo prebuild may still work)"

# LAN IP for bundled env vars.
# Prefer first non-loopback, non-docker (172.17-31), non-virtual IPv4.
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
  export EXPO_PUBLIC_API_URL="$API_OVERRIDE"
  say "EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL (from --api)"
elif [[ -n "$HOST_OVERRIDE" ]]; then
  export EXPO_PUBLIC_API_URL="https://${HOST_OVERRIDE}/api/v1"
  say "EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL (from --host)"
elif [[ -n "${EXPO_PUBLIC_API_URL:-}" ]]; then
  say "EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL (from env)"
else
  LAN_IP="${LAN_IP:-$(resolve_lan_ip)}"
  [[ -n "${LAN_IP:-}" ]] || die "could not detect LAN IP; pass --ip / --host / --api, or set EXPO_PUBLIC_API_URL"
  export EXPO_PUBLIC_API_URL="http://${LAN_IP}/api/v1"
  say "EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL"
fi

# WS:
if [[ -n "$WS_OVERRIDE" ]]; then
  export EXPO_PUBLIC_WS_URL="$WS_OVERRIDE"
  say "EXPO_PUBLIC_WS_URL=$EXPO_PUBLIC_WS_URL (from --ws)"
elif [[ -n "$HOST_OVERRIDE" ]]; then
  export EXPO_PUBLIC_WS_URL="wss://${HOST_OVERRIDE}/ws"
  say "EXPO_PUBLIC_WS_URL=$EXPO_PUBLIC_WS_URL (from --host)"
elif [[ -n "${EXPO_PUBLIC_WS_URL:-}" ]]; then
  say "EXPO_PUBLIC_WS_URL=$EXPO_PUBLIC_WS_URL (from env)"
else
  LAN_IP="${LAN_IP:-$(resolve_lan_ip)}"
  [[ -n "${LAN_IP:-}" ]] || die "could not detect LAN IP; pass --ip / --host / --ws, or set EXPO_PUBLIC_WS_URL"
  export EXPO_PUBLIC_WS_URL="ws://${LAN_IP}/ws"
  say "EXPO_PUBLIC_WS_URL=$EXPO_PUBLIC_WS_URL"
fi

# ---------- splash placeholder ----------
# expo-splash-screen plugin writes @drawable/splashscreen_logo into styles.xml.
# Without an "image" in app.json it fails at aapt2 link. Ensure both exist.
ensure_splash_ready() {
  # 1) ensure placeholder PNG exists
  if [[ ! -f "$SPLASH_IMAGE_REL" ]]; then
    say "creating splash placeholder at $SPLASH_IMAGE_REL"
    mkdir -p "$(dirname "$SPLASH_IMAGE_REL")"
    # minimal 1x1 transparent PNG
    base64 -d > "$SPLASH_IMAGE_REL" <<'PNG_B64'
iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8A
AAAASUVORK5CYII=
PNG_B64
  fi

  # 2) ensure app.json expo-splash-screen plugin has "image" key
  local has_image
  has_image="$(node -e '
    const j = JSON.parse(require("fs").readFileSync("app.json","utf8"));
    const p = (j.expo?.plugins || []).find(pl => Array.isArray(pl) && pl[0] === "expo-splash-screen");
    process.stdout.write(p && p[1] && p[1].image ? "yes" : "no");
  ')"
  if [[ "$has_image" != "yes" ]]; then
    say "patching app.json expo-splash-screen.image → ./$SPLASH_IMAGE_REL"
    node -e '
      const fs = require("fs");
      const j  = JSON.parse(fs.readFileSync("app.json","utf8"));
      const pl = (j.expo?.plugins || []).find(p => Array.isArray(p) && p[0] === "expo-splash-screen");
      if (pl) { pl[1] = pl[1] || {}; pl[1].image = "./src/assets/splash-logo.png"; }
      fs.writeFileSync("app.json", JSON.stringify(j, null, 2) + "\n");
    ' || die "failed to patch app.json"
    # app.json changed → force re-prebuild
    NEEDS_PREBUILD=1
  fi
}
NEEDS_PREBUILD=0
ensure_splash_ready

# ---------- prebuild ----------
# Always sync app.json → android/ (idempotent, keeps app.json as source of truth).
# --clean only when requested or android/ absent.
if [[ $CLEAN -eq 1 || ! -d android || $NEEDS_PREBUILD -eq 1 ]]; then
  if [[ $CLEAN -eq 1 ]]; then
    say "expo prebuild --clean"
    npx expo prebuild --platform android --clean
  else
    say "expo prebuild (sync)"
    npx expo prebuild --platform android
  fi
fi

# ---------- ndkVersion override ----------
# prebuild rewrites android/build.gradle; default ndk may not be installed.
if [[ -f android/build.gradle ]]; then
  if ! grep -q "ndkVersion = \"$NDK_VERSION\"" android/build.gradle; then
    say "patching ndkVersion → $NDK_VERSION in android/build.gradle"
    # replace any existing ndkVersion = "..." line; otherwise inject inside ext { }
    if grep -qE 'ndkVersion[[:space:]]*=' android/build.gradle; then
      sed -i -E "s|ndkVersion[[:space:]]*=[[:space:]]*\"[^\"]*\"|ndkVersion = \"$NDK_VERSION\"|" android/build.gradle
    else
      sed -i -E "/^[[:space:]]*ext[[:space:]]*\{/a\\        ndkVersion = \"$NDK_VERSION\"" android/build.gradle
    fi
  fi
fi

# ---------- gradle ----------
export JAVA_HOME="$JDK_HOME"
export ANDROID_HOME="$SDK_HOME"
export ANDROID_SDK_ROOT="$SDK_HOME"
export PATH="$JAVA_HOME/bin:$PATH"

LOG="$(mktemp -t android-build.XXXXXX.log)"
say "gradle assembleRelease → $LOG"
set +e
( cd android && ./gradlew assembleRelease --console=plain ) 2>&1 | tee "$LOG"
STATUS=${PIPESTATUS[0]}
set -e

# ---------- result ----------
APK="android/app/build/outputs/apk/release/app-release.apk"
if [[ $STATUS -eq 0 && -f "$APK" ]]; then
  SIZE="$(du -h "$APK" | awk '{print $1}')"
  ok "build succeeded: $APK ($SIZE)"
  exit 0
fi

# failure: extract readable error summary
printf "\n%s==== BUILD FAILED ====%s\n" "$BOLD$R" "$N" >&2

# 1) the "FAILED" task line
FAILED_TASK="$(grep -E '^> Task .* FAILED$' "$LOG" | tail -n1 || true)"
[[ -n "$FAILED_TASK" ]] && printf "%sFailed task:%s %s\n" "$BOLD" "$N" "$FAILED_TASK" >&2

# 2) the "What went wrong" block (gradle puts it after "* What went wrong:")
printf "\n%s--- what went wrong ---%s\n" "$BOLD" "$N" >&2
awk '
  /^\* What went wrong:/ { inblock=1; print; next }
  inblock && /^\* Try:/  { exit }
  inblock                { print }
' "$LOG" >&2

# 3) distinct aapt2 / compile / linker errors
ERRORS="$(grep -E '(error:|\bERROR\b|FAILURE:|Exception:|error: )' "$LOG" \
          | grep -vE 'warning:|^> Task' \
          | sort -u)"
if [[ -n "$ERRORS" ]]; then
  printf "\n%s--- error lines ---%s\n" "$BOLD" "$N" >&2
  printf "%s\n" "$ERRORS" >&2
fi

# 4) hints for known footguns
printf "\n%s--- hints ---%s\n" "$BOLD" "$N" >&2
if grep -q "splashscreen_logo" "$LOG"; then
  cat >&2 <<EOF
• splashscreen_logo missing → ensure $SPLASH_IMAGE_REL exists and app.json
  expo-splash-screen plugin has "image": "./src/assets/splash-logo.png".
EOF
fi
if grep -qiE "ndk (.*not installed|version .* not found)" "$LOG"; then
  cat >&2 <<EOF
• NDK mismatch → set NDK_VERSION env or install matching NDK under
  \$ANDROID_SDK_ROOT/ndk/. Installed: $(ls "$SDK_HOME/ndk" 2>/dev/null | tr '\n' ' ')
EOF
fi
if grep -q "SDK location not found" "$LOG"; then
  cat >&2 <<EOF
• ANDROID_SDK_ROOT not seen by Gradle → re-run with SDK_HOME set.
EOF
fi
if grep -qE "lib/.*/libworklets\.so" "$LOG"; then
  cat >&2 <<EOF
• duplicate libworklets.so → add to android/app/build.gradle:
    packagingOptions { jniLibs { pickFirsts += ['lib/**/libworklets.so'] } }
EOF
fi
if grep -q "EACCES" "$LOG"; then
  cat >&2 <<EOF
• EACCES → a mountpoint (docker volume?) blocks writes. Stop container
  and rmdir offending path, then retry.
EOF
fi

printf "\nfull log: %s\n" "$LOG" >&2
exit "$STATUS"
