---
title: Audio System — Phase 2 Tauri
tags:
  - audio
  - tauri
  - desktop
  - phase-2
date: 2026-05-08
status: shipped
---

# Audio System — Phase 2 Tauri Desktop Wrapper

> [!abstract] Goal
> Wrap the existing Next.js frontend in a Tauri v2 native shell so the meeting recorder gets full OS audio access without the browser screen-share permission prompt. No frontend rewrite — Tauri embeds the existing web app via WebKitGTK (Linux) / WebView2 (Windows) / WKWebView (macOS).

Related: [[Audio System — Plan]] · [[Audio System — Phase 2 Status]] · [[Audio System — Tasks]]

---

## BD Task

`projects-plii` — Tauri desktop app — wrap Next.js for native audio access

---

## File Layout

```
projects/
├── frontend/               ← unchanged Next.js app
│   └── src/
│       ├── lib/tauriEnv.ts          ← NEW: isTauri() + needsDisplayMediaForSystemAudio()
│       ├── hooks/use-audio-recorder.ts  ← patched: skips getDisplayMedia inside Tauri
│       └── components/AudioRecorder.tsx ← patched: hint text differs in Tauri mode
└── src-tauri/              ← NEW: Rust/Tauri shell
    ├── Cargo.toml
    ├── build.rs
    ├── tauri.conf.json
    ├── entitlements.plist  ← macOS audio + JIT entitlements
    ├── icons/              ← RGBA PNG + icns + ico (generated with magick)
    └── src/
        ├── main.rs
        └── lib.rs          ← Tauri commands: check_audio_permission, app_version
```

---

## Prerequisites

### Rust toolchain

Already present on the dev box (`rustc 1.95.0`). For a fresh machine:

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
source ~/.cargo/env
```

### Tauri CLI v2

```bash
cargo install tauri-cli --version "^2.0" --locked
# installs to ~/.cargo/bin/cargo-tauri
export PATH="$HOME/.cargo/bin:$PATH"
```

### Linux system libraries

```bash
# Arch Linux (already satisfied on the dev box)
sudo pacman -S webkit2gtk-4.1 gtk3 libayatana-appindicator

# Ubuntu / Debian
sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev \
  libayatana-appindicator3-dev librsvg2-dev
```

> [!note] pkg-config check
> Run `pkg-config --libs webkit2gtk-4.1` — if it returns `-lwebkit2gtk-4.1 ...` you are ready.

### Windows / macOS

No extra system libs needed. macOS requires Xcode command-line tools (`xcode-select --install`). Windows requires WebView2 runtime (ships with Windows 11 / Edge, or download the Evergreen bootstrapper).

---

## Running in dev mode

```bash
# Terminal 1 — Next.js dev server (Tauri's beforeDevCommand starts this automatically,
#              but you can also start it manually)
cd frontend && pnpm dev          # listens on :3000

# Terminal 2 — Tauri dev shell (points devUrl at :3000)
export PATH="$HOME/.cargo/bin:$PATH"
cd <project-root>
pnpm desktop:dev
# or: cargo tauri dev --config src-tauri/tauri.conf.json
```

Tauri opens a native window loading `http://localhost:3000`. The Next.js rewrite proxy forwards `/api/*` to the FastAPI backend at `http://api:8000` (or whatever `API_INTERNAL_URL` is set to).

> [!warning] Backend must be running
> The desktop app still talks to the same FastAPI backend. Start it with `docker compose up` before launching the desktop app.

---

## Building a distributable

```bash
export PATH="$HOME/.cargo/bin:$PATH"
pnpm desktop:build
# or: cargo tauri build --config src-tauri/tauri.conf.json
```

Outputs land in `src-tauri/target/release/bundle/`:

| Platform | Format | Path |
|---|---|---|
| Linux | `.deb` | `bundle/deb/hokimiyat-desktop_0.1.0_amd64.deb` |
| Linux | AppImage | `bundle/appimage/hokimiyat-desktop_0.1.0_amd64.AppImage` |
| macOS | `.dmg` | `bundle/dmg/Hokimiyat Desktop_0.1.0_x64.dmg` |
| Windows | `.msi` | `bundle/msi/Hokimiyat Desktop_0.1.0_x64_en-US.msi` |
| Windows | NSIS | `bundle/nsis/Hokimiyat Desktop_0.1.0_x64-setup.exe` |

> [!warning] Production frontendDist
> `tauri.conf.json` sets `frontendDist: ../frontend/.next/standalone`. For a fully static Tauri bundle the Next.js app must be buildable as static export, but the current config uses `output: standalone` (requires a Node.js server). The recommended production pattern is: ship the standalone Next.js server as a Tauri sidecar binary, or run `next start` as a background process alongside the desktop app. This is deferred — the primary workflow for `plii` is `cargo tauri dev` pointing at a running `next dev`.

---

## How audio permission works

### Linux (primary dev box)

WebKitGTK honours `getUserMedia` calls at the OS level. PulseAudio / PipeWire controls device access by group membership (`audio` group). No screen-share picker appears — the browser-level microphone permission dialog shows once, then is remembered by WebKitGTK's permission store.

System audio loopback (equivalent to screen-share audio in a browser) is available by selecting a PipeWire **monitor source** device in `getUserMedia({ audio: true })`. The user picks it from the browser device picker — no extra prompt.

### macOS

Tauri declares `com.apple.security.device.audio-input` in `entitlements.plist`. On first launch macOS shows a single "Allow microphone access?" dialog — no screen-share. `macOSPrivateApi: true` in `tauri.conf.json` enables system audio capture via Core Audio.

### Windows

WebView2 uses the Windows permission model. A one-time microphone permission dialog appears on first use. No screen-share required.

---

## Frontend changes (no functional rewrite)

Two new helpers were added to the existing frontend — no recorder logic changed.

### `frontend/src/lib/tauriEnv.ts` (new)

```ts
export function isTauri(): boolean {
  if (typeof window === "undefined") return false;
  return typeof window.__TAURI_INTERNALS__ !== "undefined";
}

export function needsDisplayMediaForSystemAudio(): boolean {
  if (isTauri()) return false;   // native OS audio — no screen picker
  return typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getDisplayMedia === "function";
}
```

### `use-audio-recorder.ts` patch

The `getDisplayMedia` guard changed from:

```ts
if (!micOnly && navigator.mediaDevices?.getDisplayMedia) {
```

to:

```ts
if (!micOnly && needsDisplayMediaForSystemAudio()) {
```

Inside Tauri `needsDisplayMediaForSystemAudio()` returns `false`, so the screen-share picker branch is never entered. The recorder falls through to `getUserMedia({ audio: true })` only.

### `AudioRecorder.tsx` patch

Idle hint text now branches on `isTauri()`:
- Browser: "You will be asked to share your screen/audio…"
- Desktop: "No screen-share prompt — native OS audio access is active."

---

## Tauri commands exposed to the frontend

| Command | Return | Purpose |
|---|---|---|
| `check_audio_permission` | `bool` | Always `true` on Linux/Win; on macOS signals entitlement granted |
| `app_version` | `string` | `"0.1.0"` — for display in settings/about |

Invoke from the frontend:

```ts
import { invoke } from "@tauri-apps/api/core";
const ok = await invoke<boolean>("check_audio_permission");
```

> [!note] @tauri-apps/api not yet added to package.json
> The frontend does not yet call any Tauri command. Add `@tauri-apps/api` as a frontend dependency when the first command invocation is needed (e.g. for `projects-t8ve` SQLite queue).

---

## Known gotchas

> [!warning] Icon format
> Tauri v2 `generate_context!()` macro validates icon files at compile time. Icons **must** be RGBA PNG. Generate with:
> `magick icon_512.png -resize 32x32 -define png:color-type=6 32x32.png`
> The `convert` alias (IMv7 deprecated) still works but emits warnings.

> [!warning] `dangerousUseHttpScheme` removed
> This field does not exist in Tauri v2's security schema. Removing it fixes the `build-script-build` exit-status-1 error from `tauri-build`.

> [!warning] ESLint not initialised
> `pnpm lint` in `frontend/` prompts interactively for ESLint config — pre-existing project state, not introduced by this task.

> [!warning] Production bundling requires sidecar or hosted backend
> `frontendDist: ../frontend/.next/standalone` points at a standalone Next.js server output, not a static export. For a fully offline distributable, either: (a) bundle a Node.js sidecar that runs `next start`, or (b) configure a `NEXT_PUBLIC_API_BASE_URL` env var and rebuild Next.js as static export with `output: "export"`. This is deferred to a follow-up.

---

## Background Recording + System Tray (`projects-8lo4`) — shipped

> [!success] Tray architecture (2026-05-08)
> System tray is provided by the built-in `tray-icon` feature of the `tauri` crate (v2.11.1). No separate plugin required — `libayatana-appindicator3-1` is the only Linux system lib needed and was already present.

### Tray menu surface

| Menu item | Event emitted to JS | Action |
|---|---|---|
| Open App | — | `w.show(); w.set_focus()` directly in Rust |
| Pause Recording | `tray:pause` | JS calls `recorder.pause()` |
| Stop Recording | `tray:stop` | JS calls `handleStop()` (graceful stop + drain + end session) |
| Left-click icon | — | Same as Open App |

### Close / hide behaviour

Window close button (`CloseRequested`) calls `api.prevent_close()` and hides the window. The process stays alive. The Chromium renderer keeps running — `MediaRecorder.ondataavailable` keeps firing, `setTimeout` / `setInterval` are not throttled. The app only truly exits on OS SIGTERM / SIGKILL or when a future "Quit" menu item is added.

> [!note] Minimized vs hidden
> Chromium throttles **background tabs** (Page Visibility API), not minimized/hidden windows inside an app process. A minimized or tray-hidden Tauri window still runs JS at full speed. No Page Visibility API workaround is needed — the window is never made a background tab; it is a separate OS window.

### Tray icon states

| State | Icon |
|---|---|
| Idle / stopped | `icons/32x32.png` (default) |
| Recording | `icons/icon_recording.png` (red-tinted, generated from base icon via `magick -colorize 60`) |

State is updated by calling the `set_tray_recording_state` Tauri command from `useTrayEvents` whenever `recorder.state` changes.

### Frontend wiring

`frontend/src/hooks/use-tray-events.ts` — new hook. Subscribes to `tray:pause` / `tray:stop` via `window.__TAURI_INTERNALS__.listen`. Uses refs for stable handler closure (no stale-closure bug). Syncs tray icon via `tauriInvoke("set_tray_recording_state", { recording })`. No-op in browser.

`Window.__TAURI_INTERNALS__` type extended in `tauriEnv.ts` to include `listen<T>()`.

`AudioRecorder.tsx` calls `useTrayEvents({ state, pause, stop: handleStop })` after `handleStop` is defined.

### Test procedure (Linux)

```bash
# 1. Start Tauri dev app
pnpm desktop:dev

# 2. Click "Start Recording" in the UI — red dot appears + tray icon turns red

# 3. Click X on the window → window hides, tray icon stays

# 4. Let it record for 30s (check backend logs: POST /api/audio/chunk continues)

# 5. Right-click tray → "Open App" → window reappears, recording still active

# 6. Right-click tray → "Stop Recording" → session finalises, tray icon resets

# 7. Right-click tray → "Pause Recording" → recorder pauses (no new chunks)
```

> [!success] Expected result
> Audio chunks continue to upload during the hidden-window period. `sqlite3 ~/.config/hokimiyat-desktop/audio_chunk_queue.db "SELECT COUNT(*) FROM chunks WHERE status='pending';"` should approach 0 while the app is hidden.

---

## Next steps

| BD ID | Task | Notes |
|---|---|---|
| `projects-t8ve` | SQLite local queue inside Tauri | ✓ shipped |
| `projects-8lo4` | Background recording | ✓ shipped — tray + close-to-hide |
| `projects-iyxa` | Tauri production bundle — Next.js sidecar or static export | open · blocks distributable demo |
| `projects-a1vq` | Tauri CSP + API base URL — env-driven, not hard-coded localhost | open · blocks remote-backend demo |
| follow-up (no id) | Add "Quit" tray menu item | Currently app only exits on OS signal. |
