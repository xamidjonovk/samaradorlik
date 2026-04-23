import * as SecureStore from "expo-secure-store";
import { uz, type Dict } from "./locales/uz";
import { en } from "./locales/en";

export type Locale = "uz" | "en";

const DICTS: Record<Locale, Dict> = { uz, en };
const DEFAULT_LOCALE: Locale = "uz";
const LOCALE_STORAGE_KEY = "app_locale";

let currentLocale: Locale = DEFAULT_LOCALE;
const listeners = new Set<(l: Locale) => void>();

function normalizeTag(tag: string | undefined | null): Locale | null {
  if (!tag) return null;
  const lang = tag.toLowerCase().split(/[-_]/)[0];
  if (lang === "uz" || lang === "en") return lang;
  return null;
}

export function detectDeviceLocale(): Locale {
  // Hermes 0.14+ ships Intl; no expo-localization needed.
  try {
    const tag = new Intl.DateTimeFormat().resolvedOptions().locale;
    return normalizeTag(tag) ?? DEFAULT_LOCALE;
  } catch {
    return DEFAULT_LOCALE;
  }
}

export async function initLocale(): Promise<Locale> {
  try {
    const stored = await SecureStore.getItemAsync(LOCALE_STORAGE_KEY);
    const parsed = normalizeTag(stored);
    if (parsed) {
      currentLocale = parsed;
      return parsed;
    }
  } catch {
    // fall through to device detection
  }
  const detected = detectDeviceLocale();
  currentLocale = detected;
  return detected;
}

export function getLocale(): Locale {
  return currentLocale;
}

export function setLocale(next: Locale) {
  if (next === currentLocale) return;
  currentLocale = next;
  SecureStore.setItemAsync(LOCALE_STORAGE_KEY, next).catch(() => {});
  listeners.forEach((cb) => cb(next));
}

export function onLocaleChange(cb: (l: Locale) => void) {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

function resolve(dict: Dict, key: string): string | undefined {
  const parts = key.split(".");
  let cur: unknown = dict;
  for (const p of parts) {
    if (cur && typeof cur === "object" && p in (cur as Record<string, unknown>)) {
      cur = (cur as Record<string, unknown>)[p];
    } else {
      return undefined;
    }
  }
  return typeof cur === "string" ? cur : undefined;
}

function interpolate(template: string, params?: Record<string, string | number>): string {
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (_, k) => {
    const v = params[k];
    return v === undefined ? `{${k}}` : String(v);
  });
}

export function t(key: string, params?: Record<string, string | number>): string {
  const dict = DICTS[currentLocale] ?? DICTS[DEFAULT_LOCALE];
  const fallback = DICTS[DEFAULT_LOCALE];
  const raw = resolve(dict, key) ?? resolve(fallback, key) ?? key;
  return interpolate(raw, params);
}
