---
title: Region Analytics — Design System Alignment
tags: [frontend, design-system, region]
date: 2026-06-25
status: done
---

# Region Analytics — Design System Alignment

De-slopped the `/region*` analytics pages so they match the core app's
neutral **shadcn/Tailwind** design system instead of the imported gradient /
glassmorphism look. See [[region-analyzer-merged-into-core-as-domain-app]].

> [!success] Outcome
> `/region` chrome now reads as part of the product, not a bolted-on tool.

## What changed

- **`region.css`** — rewritten to design tokens (`rgb(var(--card|border|primary|secondary|muted|destructive))`).
  Removed: radial-gradient page background, `backdrop-filter` glassmorphism,
  blue→cyan gradients, `Space Grotesk` font override, 999px pill radii.
  Card radius `var(--r-radius: 0.5rem)` = Tailwind `rounded-lg`; controls
  `0.375rem` = `rounded-md` (matches `tailwind.config` `lg=radius+4px`, `md=radius+2px`).
- **`RegionAnalytics.tsx`** —
  - Removed the **TV logo / brand block**; search bar moved to the **left**,
    territory `<select>` pushed right (`margin-left:auto`).
  - **Voice search fixed**: `SpeechRecognition` now `continuous`+`interimResults`,
    records until the user presses stop, transcript builds into the input live,
    auto-submits on stop. Mic button **swaps icon `mic` ⇄ `stop`** (MSIcon) and
    turns destructive-red while listening.
  - Removed emojis from tabs / headings; `MSIcon` for send/mic/close.
- **`options.ts`** — ECharts **gradient bars → solid**; dropped `Space Grotesk`.

## Gotchas

> [!note] Charts keep a blue (`#2563eb`) primary data series — legitimate data-viz,
> not chrome slop. `--chart-*` tokens exist in `globals.css` if a future pass wants
> full token-driven chart theming (also enables dark-mode chart adaptation).

> [!warning] `.r-header` is `position: sticky` inside the app shell. Watch for
> double-sticky / z-index interplay if the shell header changes.

## Follow-up refinements

- **Removed the in-page `.r-tabs` nav** from `RegionAnalytics.tsx` (plus the
  now-dead `TABS` const and CSS). Section navigation is **sidebar-only**;
  `activeTab` is still driven by the URL slug, so deep-links keep working.
- **Unified scrollbar** — added `.scroll-thin` utility in `globals.css`
  (thin, `rgb(var(--muted-foreground)/0.4)` thumb, transparent track) and applied
  it to **both** the dark sidebar `<nav>` and the page `<main>` in
  `app/(app)/layout.tsx`. Browsers themed the dark sidebar's default scrollbar
  differently from the light page; the shared class makes them identical.
