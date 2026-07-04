---
title: Audio System — W5 Meetings Redesign
tags:
  - audio
  - frontend
  - ui
  - w5
  - meetings
date: 2026-07-03
status: done
---

# Audio System — W5 Meetings Redesign

Redesign of `/meetings` (Yig'ilishlar) to the **W5** hi-fi mockup from the
Claude Design project *TTDesign system technical task* (`Web.dc.html`, section
`#meetings`). BankDash direction — round cards, soft drop shadow, deep-indigo
text (`#343C6A` / `#20233F`).

> [!note] Source
> Design imported read-only via the design MCP (`DesignSync` →
> `get_file Web.dc.html`). W5 spec line: *"Yig'ilishlar — audio → AI vazifa
> ajratish · Yozib olish · to'lqin shakli · AI takliflari (qabul/rad) ·
> sessiyalar jadvali"*.

## Layout (top → bottom)

```mermaid
flowchart TD
  H[Header: Yig'ilishlar + subtitle + Analitika link]
  subgraph Row["W5 top row (2-col)"]
    L[Left 400px: SHABLON card + AudioRecorder dark shell]
    R[Right flex: AiTaskReviewPanel / empty-state]
  end
  A[MeetingAnalyticsDashboard — extra, NOT in W5]
  S[SessionList — W5 table]
  H --> Row --> A --> S
```

- **Top row** — `flex-col lg:flex-row`. Left column fixed `400px` (template
  selector + recorder); right column fills remaining width (AI review or an
  empty-state card when no session has ended).
- **Analitika** — the stat cards + bar chart block. **Not part of W5** — it is
  a project add-on, placed directly above the sessions table per request.
- **So'nggi sessiyalar** — W5 **table** (was a `<ul>` list): columns
  `SARLAVHA / SANA / DAVOMIYLIK / TRANSKRIPSIYA / HOLAT`, chip-styled status,
  horizontal scroll wrapper (`min-w-[560px]`) so it never breaks page width.

## Components changed

| File | Change |
|---|---|
| `frontend/src/app/(app)/meetings/page.tsx` | Full reflow to W5; `SessionList` rewritten as table; removed `Badge`/`STATUS_VARIANT`. |
| `frontend/src/components/AudioRecorder.tsx` | Restyled to W5 dark gradient shell — `YOZILMOQDA` pulse, JetBrains-mono-style timer, waveform, circular pause/stop/upload controls. Added local elapsed-time timer. Removed `Button`/`MicIcon`/`PulseDot`. |
| `frontend/src/components/AiTaskReviewPanel.tsx` | W5 card — gradient `auto_awesome` icon header, `Barchasini rad` + `N tasini yaratish` bulk actions, candidate rows with leading check square + dept/priority/deadline chips. Added `approveAll`/`rejectAll`. |
| `frontend/src/app/layout.tsx` | Load **Material Symbols Rounded** Google Font (icons). |
| `frontend/src/app/globals.css` | `@keyframes micpulse` + `dline` for recorder animations. |

## Gotchas

> [!warning] Recorder logic untouched
> Only the render layer of `AudioRecorder` was reskinned. The chunk pipeline,
> upload SW, drain-on-stop, heartbeat, and Tauri tray wiring are unchanged.
> The elapsed timer is **presentational only** — decoupled from chunk counts.

- **Waveform colour** — `AudioVisualizer` paints its canvas using the inherited
  CSS `color`. Inside the dark card it must be given a light colour
  (`text-[#7C9BFF]`) or the bars render invisible.
- **Material Symbols** — every icon sets an inline
  `style={{ fontFamily: "'Material Symbols Rounded'" }}`; the `font-[...]`
  Tailwind class alone does not resolve the multi-word family.
- **Sessions task-count** — W5's last column shows "N vazifa"; the session list
  DTO has no per-session task count, so the table maps `has_transcript` →
  Tayyor / status chip instead of inventing a number.

## Related
[[Audio System — Human Review Gate]] · [[Audio System — Phase 1 Status]] ·
[[Audio System — Recorder Hardening]]
