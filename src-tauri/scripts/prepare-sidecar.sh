#!/usr/bin/env bash
# prepare-sidecar.sh — called by tauri.conf.json beforeBuildCommand.
#
# Steps:
#   1. Build Next.js in standalone mode (if not already built)
#   2. Copy the standalone output into src-tauri/binaries/nextjs-standalone/
#   3. Copy the bundled node_modules/.bin/node (or system node) as the sidecar
#      binary at src-tauri/binaries/node-server-<target-triple>
#
# The Tauri sidecar binary name must match:
#   binaries/node-server-<rustc-target-triple>
# e.g. binaries/node-server-x86_64-unknown-linux-gnu

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TAURI_DIR="$(dirname "$SCRIPT_DIR")"
REPO_ROOT="$(dirname "$TAURI_DIR")"
FRONTEND_DIR="$REPO_ROOT/frontend"
BINARIES_DIR="$TAURI_DIR/binaries"
STANDALONE_DIR="$BINARIES_DIR/nextjs-standalone"

echo "[sidecar] Building Next.js standalone..."
cd "$FRONTEND_DIR"
pnpm build

echo "[sidecar] Syncing standalone output..."
rm -rf "$STANDALONE_DIR"
cp -a "$FRONTEND_DIR/.next/standalone" "$STANDALONE_DIR"
# Copy static assets needed by standalone server
mkdir -p "$STANDALONE_DIR/.next/static"
cp -a "$FRONTEND_DIR/.next/static/." "$STANDALONE_DIR/.next/static/"
# Copy public dir
if [ -d "$FRONTEND_DIR/public" ]; then
  cp -a "$FRONTEND_DIR/public/." "$STANDALONE_DIR/public/"
fi

echo "[sidecar] Resolving Node.js binary..."
NODE_BIN="$(which node)"
if [ -z "$NODE_BIN" ]; then
  echo "[sidecar] ERROR: node not found in PATH" >&2
  exit 1
fi
echo "[sidecar] Using node: $NODE_BIN ($(node --version))"

# Determine the Rust target triple (rustc -vV; or use CARGO_BUILD_TARGET env if set)
TARGET_TRIPLE="${CARGO_BUILD_TARGET:-$(rustc -vV 2>/dev/null | sed -n 's/^host: //p')}"
if [ -z "$TARGET_TRIPLE" ]; then
  echo "[sidecar] ERROR: could not determine target triple" >&2
  exit 1
fi

SIDECAR_DEST="$BINARIES_DIR/node-server-${TARGET_TRIPLE}"
echo "[sidecar] Copying $NODE_BIN → $SIDECAR_DEST"
mkdir -p "$BINARIES_DIR"
cp "$NODE_BIN" "$SIDECAR_DEST"

echo "[sidecar] Done. Sidecar: $SIDECAR_DEST"
