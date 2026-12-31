import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Clock,
  Globe,
  Link as LinkIcon,
  Pause,
  Play,
  RefreshCw,
  Rss,
  Trash2,
} from "lucide-react";
import { AppShell } from "../components/AppShell";
import { CompleteProfileCard } from "../components/CompleteProfileCard";
import { WatchCreator } from "../components/WatchCreator";
import { apiDelete, apiRequest, ApiError } from "../lib/api";
import {
  CheckRunSchema,
  WatchListResponseSchema,
  WatchSchema,
  type Watch,
} from "../lib/schemas";
import {
  computeServerOffsetMs,
  formatCountdown,
  formatInterval,
  formatRelativeTime,
} from "../lib/time";

export const STATUS_STYLES: Record<string, string> = {
  ACTIVE: "bg-[#132a1c] text-[#81c995] border-[#245334]",
  PAUSED: "bg-[#232833] text-[#c4c7c5] border-[#3b4250]",
  TRIGGERED: "bg-[#004a77] text-[#c2e7ff] border-[#1f6da0]",
  EXPIRED: "bg-[#2c2410] text-[#fdd663] border-[#5a4a1b]",
  ARCHIVED: "bg-[#1f242d] text-[#8e918f] border-[#323946]",
  ERROR: "bg-[#331918] text-[#f28b82] border-[#612d2b]",
};

export const SOURCE_LABELS: Record<string, string> = {
  WEB_SEARCH: "Web Search",
  RSS_FEED: "Feed",
  DIRECT_URL: "Webpage",
};

const FILTER_STATUSES = [
  "ALL",
  "ACTIVE",
  "TRIGGERED",
  "PAUSED",
  "EXPIRED",
  "ARCHIVED",
  "ERROR",
] as const;

const FILTER_CATEGORIES = [
  "ALL",
  "SPORTS",
  "EXAMS",
  "NEWS",
  "MEETINGS",
  "PRICE",
  "GENERAL",
] as const;

export function DashboardPage() {
  const queryClient = useQueryClient();
  const location = useLocation();
  const initialPrompt =
    (location.state as { initialPrompt?: string } | null)?.initialPrompt ?? "";
  const [filterStatus, setFilterStatus] = useState<string>("ALL");
  const [filterCategory, setFilterCategory] = useState<string>("ALL");
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const showToast = (msg: string): void => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 4000);
  };

  const queryParams = new URLSearchParams();
  if (filterStatus !== "ALL") queryParams.set("status", filterStatus);
  if (filterCategory !== "ALL") queryParams.set("category", filterCategory);
  const qs = queryParams.toString();

  const watchesQuery = useQuery({
    queryKey: ["watches", filterStatus, filterCategory],
    queryFn: () =>
      apiRequest(`/api/v1/watches${qs ? `?${qs}` : ""}`, WatchListResponseSchema),
    staleTime: 0,
    refetchInterval: 20_000,
  });

  // Compute server clock offset ONCE per fetch (never against ticking Date.now()!)
  const serverOffsetMs = useMemo(
    () => computeServerOffsetMs(watchesQuery.data?.server_now, watchesQuery.dataUpdatedAt),
    [watchesQuery.data?.server_now, watchesQuery.dataUpdatedAt],
  );
  const statusCounts = watchesQuery.data?.status_counts ?? {};
  const totalAll = statusCounts["ALL"] ?? 0;

  const togglePauseMutation = useMutation({
    mutationFn: (w: Watch) =>
      apiRequest(`/api/v1/watches/${w.id}`, WatchSchema, {
        method: "PATCH",
        body: { status: w.status === "ACTIVE" ? "PAUSED" : "ACTIVE" },
      }),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["watches"] });
      void queryClient.invalidateQueries({ queryKey: ["watch-detail", updated.id] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });

  const checkNowMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/api/v1/watches/${id}/check-now`, CheckRunSchema, { method: "POST" }),
    onSuccess: (run) => {
      showToast(`Checked: ${run.outcome}${run.note ? ` · ${run.note}` : ""}`);
      void queryClient.invalidateQueries({ queryKey: ["watches"] });
      // Crucial fix: always invalidate watch-detail so card -> detail matches 1:1 immediately!
      void queryClient.invalidateQueries({ queryKey: ["watch-detail", run.watch_id] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (err) => {
      showToast(err instanceof ApiError ? err.message : "Check failed");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiDelete(`/api/v1/watches/${id}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["watches"] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });

  const watches = watchesQuery.data?.items ?? [];

  return (
    <AppShell>
      <div className="space-y-6">
        <CompleteProfileCard />

        <WatchCreator
          initialPrompt={initialPrompt}
          onCreated={() => showToast("Watch created and scheduled.")}
        />

        {toast && (
          <div className="fixed bottom-24 sm:bottom-6 right-4 left-4 sm:left-auto z-50 rounded-full border border-[#3c4b66] bg-[#18202c] px-5 py-3 text-xs font-medium text-[#c2e7ff] shadow-[0_8px_28px_rgba(0,0,0,0.5)]">
            {toast}
          </div>
        )}

        <section className="space-y-4">
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-semibold text-[#e3e3e3]">Your Watches</h2>
              <select
                aria-label="Filter by category"
                value={filterCategory}
                onChange={(e) => setFilterCategory(e.target.value)}
                className="oneui-input px-3 py-1.5 text-xs"
              >
                {FILTER_CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat === "ALL" ? "All categories" : cat}
                  </option>
                ))}
              </select>
            </div>

            {/* Scrollable mobile-first status pills with server-authoritative counts */}
            <div className="flex gap-2 overflow-x-auto no-scrollbar pb-1">
              {FILTER_STATUSES.map((st) => {
                const count = statusCounts[st] ?? 0;
                const active = filterStatus === st;
                return (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setFilterStatus(st)}
                    className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition min-h-[34px] tabular-nums ${
                      active
                        ? "bg-[#a8c7fa] text-[#062e6f]"
                        : "border border-[#2b313c] bg-[#1b1f27] text-[#c4c7c5] hover:bg-[#232833]"
                    }`}
                  >
                    <span>{st === "ALL" ? "All" : st[0] + st.slice(1).toLowerCase()}</span>
                    <span
                      className={`rounded-full px-1.5 py-0.2 text-[10px] ${
                        active ? "bg-[#062e6f]/15 text-[#062e6f]" : "bg-[#2d3340] text-[#c4c7c5]"
                      }`}
                    >
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {watchesQuery.isLoading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[1, 2].map((n) => (
                <div key={n} className="oneui-card h-44 animate-pulse" />
              ))}
            </div>
          ) : watches.length === 0 ? (
            <div className="oneui-card p-10 text-center">
              <CheckCircle2 className="mx-auto h-8 w-8 text-[#5f6570]" />
              <p className="mt-3 text-sm font-medium text-[#e3e3e3]">
                {totalAll > 0
                  ? `No ${filterStatus !== "ALL" ? filterStatus.toLowerCase() : ""} watches${
                      filterCategory !== "ALL" ? ` in ${filterCategory}` : ""
                    }`
                  : "No watches yet"}
              </p>
              <p className="mt-1 text-xs text-[#8e918f]">
                {totalAll > 0
                  ? "Try clearing your status or category filter to view all watches."
                  : "Type a sentence above or tap an example chip to create your first WatchBell."}
              </p>
              {totalAll > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setFilterStatus("ALL");
                    setFilterCategory("ALL");
                  }}
                  className="mt-4 rounded-full bg-[#232833] border border-[#323946] px-4 py-2 text-xs font-medium text-[#a8c7fa] hover:bg-[#2d3340]"
                >
                  Show all ({totalAll})
                </button>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {watches.map((w) => {
                const SourceIcon =
                  w.source_type === "RSS_FEED"
                    ? Rss
                    : w.source_type === "DIRECT_URL"
                      ? LinkIcon
                      : Globe;
                const badgeClass = STATUS_STYLES[w.status] ?? STATUS_STYLES["ACTIVE"];
                return (
                  <article
                    key={w.id}
                    className="oneui-card p-5 flex flex-col justify-between gap-4 hover:border-[#3c4454] transition"
                  >
                    <Link to={`/watches/${w.id}`} className="block group">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${badgeClass}`}
                          >
                            {w.status}
                          </span>
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#232833] px-2.5 py-0.5 text-[10px] font-medium text-[#c4c7c5]">
                            <SourceIcon className="h-3 w-3 text-[#a8c7fa]" />
                            {SOURCE_LABELS[w.source_type] ?? w.source_type}
                          </span>
                          <span className="rounded-full bg-[#232833] px-2.5 py-0.5 text-[10px] text-[#8e918f]">
                            {w.mode === "ONE_SHOT" ? "One-Shot" : "Recurring"}
                          </span>
                        </div>

                        <span className="inline-flex items-center gap-0.5 text-xs font-medium text-[#a8c7fa] shrink-0 group-hover:translate-x-0.5 transition">
                          Details
                          <ChevronRight className="h-3.5 w-3.5" />
                        </span>
                      </div>

                      <h3 className="mt-3 text-base font-semibold text-[#f2f4f7] line-clamp-1">
                        {w.title}
                      </h3>
                      <p className="mt-1 text-xs text-[#c4c7c5] line-clamp-2">
                        {w.condition_text}
                      </p>

                      {w.status === "ERROR" && (
                        <div className="mt-2.5 flex items-center gap-1.5 text-[11px] text-[#f28b82]">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          <span>Paused after 5 consecutive failures. Open details to inspect.</span>
                        </div>
                      )}
                    </Link>

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#2b313c] pt-3">
                      <div className="flex items-center gap-2.5 text-[11px] text-[#8e918f] tabular-nums">
                        {w.status === "ACTIVE" ? (
                          <span className="flex items-center gap-1 text-[#a8c7fa]">
                            <Clock className="h-3 w-3" />
                            {formatCountdown(w.next_check_at, serverOffsetMs, nowMs)}
                          </span>
                        ) : (
                          <span>Last: {formatRelativeTime(w.last_checked_at)}</span>
                        )}
                        <span>·</span>
                        <span>{formatInterval(w.check_interval_sec)}</span>
                        <span>·</span>
                        <span>{w.checks_run} runs</span>
                      </div>

                      <div className="flex items-center gap-1.5">
                        {w.status === "ACTIVE" && (
                          <button
                            type="button"
                            title="Check now"
                            disabled={checkNowMutation.isPending}
                            onClick={() => checkNowMutation.mutate(w.id)}
                            className="flex h-9 w-9 items-center justify-center rounded-full border border-[#323946] bg-[#232833] text-[#c4c7c5] hover:border-[#a8c7fa]/60 hover:text-[#a8c7fa] transition"
                          >
                            <RefreshCw className="h-3.5 w-3.5" />
                          </button>
                        )}
                        {(w.status === "ACTIVE" ||
                          w.status === "PAUSED" ||
                          w.status === "ERROR") && (
                          <button
                            type="button"
                            title={w.status === "ACTIVE" ? "Pause" : "Resume"}
                            onClick={() => togglePauseMutation.mutate(w)}
                            className="flex h-9 w-9 items-center justify-center rounded-full border border-[#323946] bg-[#232833] text-[#c4c7c5] hover:border-[#a8c7fa]/60 hover:text-[#a8c7fa] transition"
                          >
                            {w.status === "ACTIVE" ? (
                              <Pause className="h-3.5 w-3.5" />
                            ) : (
                              <Play className="h-3.5 w-3.5" />
                            )}
                          </button>
                        )}
                        <button
                          type="button"
                          title="Delete watch"
                          onClick={() => deleteMutation.mutate(w.id)}
                          className="flex h-9 w-9 items-center justify-center rounded-full border border-[#323946] bg-[#232833] text-[#8e918f] hover:border-[#612d2b] hover:text-[#f28b82] transition"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
