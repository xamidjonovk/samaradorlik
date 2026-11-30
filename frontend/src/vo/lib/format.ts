/**
 * Format seconds as HH:MM:SS
 */
export function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  return [h, m, s].map((v) => String(v).padStart(2, "0")).join(":");
}

/**
 * Format an ISO date string to Uzbek-friendly date
 * e.g. "7-may, 2026, 14:35"
 */
export function formatDate(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleString("uz-Latn-UZ", {
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/**
 * Format an ISO date string to short date only
 * e.g. "7-may, 2026"
 */
export function formatDateShort(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleDateString("uz-Latn-UZ", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

/**
 * Format seconds to human readable duration
 * e.g. "2 daqiqa 30 soniya"
 */
export function formatDurationHuman(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  if (m === 0) return `${s} soniya`;
  if (s === 0) return `${m} daqiqa`;
  return `${m} daqiqa ${s} soniya`;
}
