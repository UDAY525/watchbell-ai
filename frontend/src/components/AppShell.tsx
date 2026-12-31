import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bell, Crown, LogOut, Radar, Settings } from "lucide-react";
import { apiRequest } from "../lib/api";
import { useAuth } from "../lib/auth";
import { AlertListResponseSchema } from "../lib/schemas";
import { useWatchBellEvents } from "../lib/sse";
import { WatchBellLogo } from "./WatchBellLogo";
import type { ReactNode } from "react";

const NAV_ITEMS = [
  { to: "/app", label: "Watches", icon: Radar },
  { to: "/alerts", label: "Alerts", icon: Bell },
  { to: "/settings", label: "Profile", icon: Settings },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  useWatchBellEvents(Boolean(user));

  // Keep unread alerts badge synced in real time (invalidated on SSE alert.created)
  const alertsQuery = useQuery({
    queryKey: ["alerts"],
    queryFn: () => apiRequest("/api/v1/alerts", AlertListResponseSchema),
    enabled: Boolean(user),
    refetchInterval: 30_000,
  });

  const unreadCount = (alertsQuery.data?.items ?? []).filter(
    (a) => !a.acknowledged_at && !a.user_action,
  ).length;
  const badgeText = unreadCount > 9 ? "9+" : String(unreadCount);

  const handleLogout = async (): Promise<void> => {
    await logout();
    navigate("/");
  };

  return (
    <div className="min-h-screen bg-[#111318] text-[#e3e3e3] pb-24 sm:pb-10">
      <header className="sticky top-0 z-30 border-b border-[#232833] bg-[#111318]/90 backdrop-blur-lg">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-6">
            <Link to="/app" className="focus:outline-none">
              <WatchBellLogo size={34} />
            </Link>

            <nav className="hidden sm:flex items-center gap-1 rounded-full bg-[#1b1f27] p-1 border border-[#2b313c]">
              {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
                const active =
                  location.pathname === to ||
                  (to === "/app" && location.pathname.startsWith("/watches/"));
                const showBadge = to === "/alerts" && unreadCount > 0;
                return (
                  <Link
                    key={to}
                    to={to}
                    className={`relative flex items-center gap-2 rounded-full px-4 py-1.5 text-sm font-medium transition ${
                      active
                        ? "bg-[#004a77] text-[#c2e7ff]"
                        : "text-[#c4c7c5] hover:bg-[#232833] hover:text-[#e3e3e3]"
                    }`}
                  >
                    <span className="relative inline-flex">
                      <Icon className="h-4 w-4" />
                      {showBadge && (
                        <span
                          aria-label={`${unreadCount} unread alerts`}
                          className="absolute -right-2 -top-1.5 flex h-[17px] min-w-[17px] items-center justify-center rounded-full bg-[#ff5252] px-1 text-[9px] font-bold leading-none text-white ring-2 ring-[#1b1f27] tabular-nums"
                        >
                          {badgeText}
                        </span>
                      )}
                    </span>
                    {label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {user && user.plan_tier !== "PRO" && (
              <Link
                to="/settings#pro"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#2c2410] border border-[#6e5a20] px-3 py-1 text-[11px] font-semibold text-[#fdd663] hover:brightness-110 transition whitespace-nowrap"
              >
                <Crown className="h-3 w-3" />
                <span>Pro · ₹49</span>
              </Link>
            )}

            {user && (
              <Link
                to="/settings"
                className="hidden sm:inline-flex items-center gap-2 rounded-full bg-[#1b1f27] border border-[#2b313c] pl-1.5 pr-3 py-1 text-xs text-[#e3e3e3] hover:bg-[#232833] transition"
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#004a77] text-[11px] font-semibold text-[#c2e7ff]">
                  {user.display_name.slice(0, 1).toUpperCase()}
                </span>
                <span className="max-w-[120px] truncate">{user.display_name}</span>
              </Link>
            )}

            <button
              type="button"
              onClick={() => void handleLogout()}
              aria-label="Sign out"
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#2b313c] bg-[#1b1f27] px-3.5 text-xs font-medium text-[#c4c7c5] hover:bg-[#232833] hover:text-[#e3e3e3] transition"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 pt-5 sm:px-6 sm:pt-8">{children}</main>

      {/* Mobile-first Samsung One UI floating bottom navigation pill with unread badge */}
      <nav
        aria-label="Primary navigation"
        className="sm:hidden fixed inset-x-0 bottom-0 z-40 px-4 safe-pb pointer-events-none"
      >
        <div className="pointer-events-auto mx-auto flex max-w-sm items-center justify-around rounded-full border border-[#323946] bg-[#1b1f27]/95 p-1.5 shadow-[0_8px_32px_rgba(0,0,0,0.6)] backdrop-blur-xl">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const active =
              location.pathname === to ||
              (to === "/app" && location.pathname.startsWith("/watches/"));
            const showBadge = to === "/alerts" && unreadCount > 0;
            return (
              <Link
                key={to}
                to={to}
                className={`relative flex flex-1 flex-col items-center gap-0.5 rounded-full py-2 text-[11px] font-medium transition min-h-[48px] justify-center ${
                  active
                    ? "bg-[#004a77] text-[#c2e7ff]"
                    : "text-[#8e918f] hover:text-[#e3e3e3]"
                }`}
              >
                <span className="relative inline-flex">
                  <Icon className="h-4.5 w-4.5" />
                  {showBadge && (
                    <span
                      aria-label={`${unreadCount} unread alerts`}
                      className="absolute -right-2.5 -top-1.5 flex h-[17px] min-w-[17px] items-center justify-center rounded-full bg-[#ff5252] px-1 text-[9px] font-bold leading-none text-white ring-2 ring-[#1b1f27] tabular-nums"
                    >
                      {badgeText}
                    </span>
                  )}
                </span>
                <span>{label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
