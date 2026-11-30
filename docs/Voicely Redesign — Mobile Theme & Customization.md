---
title: Voicely Redesign — Mobile Theme & Customization
tags: [platform, android, compose, design-system, theming]
date: 2026-07-01
status: in-progress
updated: 2026-07-02
---

# Voicely Redesign — Mobile Theme & Customization

Import of the **Voicely** design (Claude Design MCP project `dfdd1ecd`, `Mobile.dc.html`)
into `platform/` (Kotlin/Compose). Purple, dark-first system replacing the old
"Notion Analysis" blue/Inter theme. Tracked under bd epic `samaradorlik-k7f`.

> [!note] Source of truth
> The design HTML tokens are authoritative. UI text is Uzbek (latin), mirrored in `en`.

## Design tokens

| Token | Value |
|---|---|
| Accent gradient | `#7C5CFC → #9D6DFF` (135°) |
| Accent light / soft | `#B58BFF` / `#C4B0FF` |
| Dark bg / card / border | `#0D0B1F` / `#1A1730` / `#2A2542` |
| Light bg / card / border | `#F4F3FB` / `#FFFFFF` / `#E9E5F5` |
| Font | Plus Jakarta Sans (variable, W200–W800) |
| Card radius | 20dp (detail 16, field 14, pill full, tabbar 34) |

Defined in `core/designsystem/theme/`: `Color.kt`, `Type.kt`, `Shape.kt`, `Theme.kt`,
`SemanticColors.kt`, `VoicelyBrush.kt`.

## Runtime UI / theme customization

Settings → **Ko'rinish va mavzu**. User-tunable, live app-wide, persisted, always
legible (curated presets only — no free hex/size).

- **Font size** slider (85–130%).
- **Text weight** — per role (Headers / Titles / Context / Badges / Times), each
  [Thin · Normal · Bold · Extra Bold]. Segmented controls.
- **Corner radius** slider (0–160%).
- **Border** — width slider (0–3×) + color preset (None / Hairline / Accent / Strong).
- **Accent color** — 6 presets, dark-mode-tuned tones.
- **Surface & text** — 4 fg/bg pairs (Voicely / Slate / Warm / Midnight), matched for contrast.
- **Reset** to defaults.

### How it flows

```mermaid
flowchart LR
  Settings --> SettingsViewModel
  SettingsViewModel --> AppPreferences
  AppPreferences -->|flows| SettingsViewModel
  SettingsViewModel -->|UiCustomization| HokimiyatNavHost
  HokimiyatNavHost --> HokimiyatTheme
  HokimiyatTheme -->|Typography/Shapes/ColorScheme| Screens
```

- `UiCustomization` + presets (`AccentPreset`, `SurfacePreset`, `BorderPreset`,
  `WeightOption`, `RoleWeights`) in `core/designsystem/theme/UiCustomization.kt`.
- `ThemeCustomize.kt` folds it into Material3 `Typography`/`Shapes`/`ColorScheme`.
- `CustomizeHelpers.kt` — composable call-site helpers: `scaledRadius(dp)`,
  `biasedWeight(base)` (resolves to a role by weight magnitude), `roleWeight(role)`,
  `customBorder()`.

> [!warning] Call-site rule
> `scaledRadius` / `biasedWeight` / `roleWeight` / `customBorder` are `@Composable` —
> never call them inside `remember {}` or a `DrawScope`; hoist to a `val` first.

## Screen changes

- **FloatingTabBar** — 34dp blur bar, raised gradient FAB, icon-tint active state.
- **TaskListScreen** — M1 greeting header, single horizontal-scroll filter row,
  collapsing header (greeting+search hide on scroll-up; filters pinned), gradient
  avatars, MCP card order. Search field owns local text (immediate edits) with
  debounced filtering; focus clears when the keyboard is dismissed.
- **LoginScreen / VoiceCaptureOverlay** — restyled to Voicely.
- **TaskDetailScreen** — full **M2 1:1** rewrite (bd `samaradorlik-nfd`, 2026-07-02).
  No app bar / tabs: ghost back + overflow (refresh menu) icon row, status/flag pill
  row, 22sp/-0.6 title, "Muddat to'xtatilgan" gradient blocker card (46dp pause tile;
  subline = active blocker count — API has no pause metadata), Muddat + Ustuvorlik
  tile pair ("Bugun/Ertaga HH:mm", danger tint when overdue/due-in-24h), uppercase
  section headers (TAVSIF / IJROCHILAR / IZOHLAR), gradient-avatar assignee cards
  with accent "· Mas'ul" suffix, gradient send-for-review CTA + 52dp square Block
  (cancel) button, hairline divider, then the **inline comment thread**: purple count
  badge, composer whose gradient submit slides down beneath the field on focus
  (animated Spacer + alpha), speech bubbles (sharp top-left) with relative times
  ("2 soat oldin" / "Kecha"). Every prior function kept: rejection banner, ancestor
  chain, sub-task tree + create CTA, tags, overdue reason, executor responses +
  descendant groups + composer, reason-gated transitions, attachment download
  spinners, comment paging ("Eskilarni ko'rish"), unread-seen signal (now fired on
  load since the thread is always visible), timestamps.
- **TaskLabels** — status pills now match the Voicely ramp both modes: Jarayonda =
  blue (`Stat*InProgress*`), Ko'rikda = purple (`Stat*Review*`); was amber/indigo.
- **Nav** — Dashboard moved out of the Tasks pager into `Route.Dashboard`, reached
  from **MoreScreen**; the tab bar hides on it.
- **Sweep** — ~26 screens: raw `RoundedCornerShape(N.dp)` → `scaledRadius`, inline
  `FontWeight.X` → `biasedWeight` so customization reaches every component.

### Task-screen polish (2026-07-02, round 2)

Follow-up pass on the task detail/list to finish M2/M5 alignment and pull the
mobile detail closer to the web drawer.

- **Flat cards (no drop shadow).** `shadowElevation` zeroed on the task screens:
  `InfoTile` / `PanelCard` / `AssigneeRow` in `TaskDetailScreen.kt` (2→0dp) and the
  task-list card in `TaskListScreen.kt` (6→0dp). Cards now read as **flat + hairline
  border** — the design-system elevation base is `0 · hairline`, and the edge comes
  from `customBorder()`, so it still honors the user's Border preset (invisible when
  they pick None). Scope was **task screens only** — nav chrome (FloatingTabBar) keeps
  its lift.
- **ESCALATED badge color bug.** The `escalated` flag chip rendered red
  (`Palette.Rose100/Rose700`), identical to `BLOCKED`. Design system §06 "Status &
  priority map" makes ESCALATED its own **pink** (fg `#FF64C8`, light container
  `#FFE6F5`). Added tokens `StatEscalated` / `StatEscalatedContLight` /
  `StatEscalatedContDark` in `Color.kt`; `flagChipColors(Escalated)` in `TaskLabels.kt`
  is now theme-aware pink (bright fg both modes, container flips light↔dark).
- **Section-header icon parity with web.** The web task drawer
  (`frontend/src/components/tasks/TaskDrawer.tsx`) prefixes every section header with
  a Material Symbol via its `MSIcon`. Mobile `SectionHeader` gained an
  `icon: ImageVector?` param, and each call site now uses the **same glyph** as web:

  | Section | Icon |
  |---|---|
  | Tavsif | `description` |
  | Muddat sabab (overdue) | `running_with_errors` |
  | Ota zanjiri / Sub-topshiriqlar | `account_tree` |
  | Teglar | `sell` |
  | Ijrochilar | `group` |
  | Ijro javoblari / descendant / Izohlar | `forum` |
  | Javob qo'shish | `add_comment` |
  | Harakatlar (transitions) | `bolt` — new header; mobile had none before |

  These glyphs are outside the core Compose icon bundle, so
  `androidx.compose.material.icons.extended` was added to `feature/tasks/build.gradle.kts`
  (the version-catalog alias existed but was unused).
- **Tags stay badges.** Detail tags already render via the `Pill` composable
  (fully-rounded, padded, `surfaceVariant` fill) — the same intent as web's
  `<Badge variant="secondary">`; kept as-is, with the new `sell` header.

> [!note] Deferred
> Web also puts icons *inside* status/flag badges (`lock` when locked, `policy` for
> escalated). Mobile flag pills have no in-badge icon yet — a follow-up that would
> touch the shared `Pill` / `flagChipColors`.

## Build

> [!warning] JDK
> The default JDK 26 breaks the Kotlin compiler. Build with:
> ```bash
> cd platform && JAVA_HOME=/usr/lib/jvm/java-17-openjdk ./gradlew :app:assembleDebug
> ```

## Remaining

Foundation + signature screens (incl. task list M1 + task detail M2) are
pixel-audited; the rest inherit the theme but are **not** yet 1:1 (Dashboard,
Calendar, Kanban, Notifications, Reports, VirtualOffice chat, TaskNew, More,
Settings). Orphaned `inter_variable.ttf` can be
deleted. See bd epic `samaradorlik-k7f` for open follow-ups.

## Related

- [[overview/Platform]] — Android app source layout, capabilities, API surface
- [[Task Flow — Assignment Rules]] — task-creation assignment gate (same `feature/tasks` module)
