/**
 * Server-synced clock offset helper.
 *
 * IMPORTANT: Capture `fetchedAtMs` ONCE when the API response arrives
 * (e.g. TanStack Query `dataUpdatedAt`), NEVER inside a 1-second render tick!
 * Otherwise `serverMs - Date.now()` cancels out every second and freezes the timer.
 */
export function computeServerOffsetMs(
  serverNowIso: string | undefined,
  fetchedAtMs: number | undefined,
): number {
  if (!serverNowIso || !fetchedAtMs) return 0;
  const serverMs = Date.parse(serverNowIso);
  if (Number.isNaN(serverMs)) return 0;
  return serverMs - fetchedAtMs;
}

export function formatCountdown(targetIso: string, offsetMs: number, nowMs: number): string {
  const targetMs = Date.parse(targetIso);
  if (Number.isNaN(targetMs)) return "—";
  const serverNowEstimate = nowMs + offsetMs;
  const diffSec = Math.max(0, Math.floor((targetMs - serverNowEstimate) / 1000));
  if (diffSec === 0) return "Due now";
  const days = Math.floor(diffSec / 86400);
  const hours = Math.floor((diffSec % 86400) / 3600);
  const mins = Math.floor((diffSec % 3600) / 60);
  const secs = diffSec % 60;
  if (days > 0) return `${days}d ${hours}h ${mins}m`;
  if (hours > 0) return `${hours}h ${String(mins).padStart(2, "0")}m ${String(secs).padStart(2, "0")}s`;
  return `${mins}m ${String(secs).padStart(2, "0")}s`;
}

export function formatInterval(seconds: number): string {
  if (seconds >= 86400 && seconds % 86400 === 0) {
    const d = seconds / 86400;
    return d === 1 ? "Every 24h" : `Every ${d}d`;
  }
  if (seconds >= 3600 && seconds % 3600 === 0) {
    return `Every ${seconds / 3600}h`;
  }
  return `Every ${Math.max(1, Math.round(seconds / 60))}m`;
}

export function formatRelativeTime(iso: string | null): string {
  if (!iso) return "Never";
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return "—";
  const diffSec = Math.floor((Date.now() - ts) / 1000);
  if (diffSec < 60) return "Just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return `${Math.floor(diffSec / 86400)}d ago`;
}

const FEATURED_TIMEZONES = [
  "Asia/Kolkata",
  "UTC",
  "Asia/Dubai",
  "Asia/Singapore",
  "Asia/Tokyo",
  "Europe/London",
  "Europe/Berlin",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "Australia/Sydney",
];

export function getTimezoneOptions(): string[] {
  const intlWithValues = Intl as unknown as {
    supportedValuesOf?: (key: string) => string[];
  };
  let all: string[] = [];
  if (typeof intlWithValues.supportedValuesOf === "function") {
    try {
      all = intlWithValues.supportedValuesOf("timeZone");
    } catch {
      all = [];
    }
  }
  const rest = all.filter((tz) => !FEATURED_TIMEZONES.includes(tz));
  return [...FEATURED_TIMEZONES, ...rest];
}
