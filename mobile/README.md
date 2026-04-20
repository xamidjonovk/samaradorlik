# hokimiyat-mobile

Expo RN app. Expo Router (file-based routing), NativeWind v4 (Tailwind in RN), TS strict.

## Dev

```bash
pnpm install               # from repo root
pnpm -C mobile start       # Expo dev server
pnpm -C mobile ios         # iOS sim
pnpm -C mobile android     # Android emu
pnpm -C mobile type-check
```

## Structure

- `app/` — file-based routes (expo-router). `_layout.tsx` wraps the Stack, `index.tsx` is the root screen.
- `global.css` — Tailwind directives (imported once from `_layout.tsx`).
- `tailwind.config.js` — NativeWind preset.
- `metro.config.js` — monorepo `watchFolders` + `nodeModulesPaths` so Metro resolves `@hokimiyat/shared` from the workspace root.
- `@hokimiyat/shared` — types + API client + validators. Import via the `@hokimiyat/shared` alias.
