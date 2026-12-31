import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  ExternalLink,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { AppShell } from "../components/AppShell";
import { apiRequest, ApiError } from "../lib/api";
import {
  CheckRunSchema,
  WatchDetailResponseSchema,
  WatchSchema,
} from "../lib/schemas";
import {
  computeServerOffsetMs,
  formatCountdown,
  formatInterval,
  formatRelativeTime,
} from "../lib/time";
import { SOURCE_LABELS, STATUS_STYLES } from "./DashboardPage";

const OUTCOME_STYLE: Record<string, string> = {
  MATCHED: "bg-[#132a1c] text-[#81c995] border-[#245334]",
  NO_CHANGE: "bg-[#232833] text-[#c4c7c5] border-[#323946]",
  CACHE_HIT: "bg-[#004a77] text-[#c2e7ff] border-[#1f6da0]",
  NO_MATCH: "bg-[#232833] text-[#c4c7c5] border-[#323946]",
  NO_RESULTS: "bg-[#1f242d] text-[#8e918f] border-[#323946]",
  QUOTA_SKIPPED: "bg-[#2c2410] text-[#fdd663] border-[#5a4a1b]",
  ERROR: "bg-[#331918] text-[#f28b82] border-[#612d2b]",
};

export function WatchDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [feedback, setFeedback] = useState<string | null>(null);

  useEffect(() => {
    const t = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);

  const detailQuery = useQuery({
    queryKey: ["watch-detail", id],
    queryFn: () =>
      apiRequest(`/api/v1/watches/${id}`, WatchDetailResponseSchema),
    enabled: Boolean(id),
    staleTime: 0,
    refetchInterval: 20_000,
  });

  const keepWatchingMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/watches/${id}/keep-watching`, WatchSchema, {
        method: "POST",
        body: { ttl_hours: 168 },
      }),
    onSuccess: () => {
      setFeedback("Re-armed as recurring watch.");
      void queryClient.invalidateQueries({ queryKey: ["watch-detail", id] });
      void queryClient.invalidateQueries({ queryKey: ["watches"] });
    },
  });

  const checkNowMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/watches/${id}/check-now`, CheckRunSchema, { method: "POST" }),
    onSuccess: (run) => {
      setFeedback(`Check completed: ${run.outcome}`);
      void queryClient.invalidateQueries({ queryKey: ["watch-detail", id] });
      void queryClient.invalidateQueries({ queryKey: ["watches"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (err) => {
      setFeedback(err instanceof ApiError ? err.message : "Could not check right now.");
    },
  });

  const watch = detailQuery.data?.watch;
  const runs = detailQuery.data?.runs ?? [];
  // Compute server clock offset ONCE per fetch (never against ticking Date.now()!)
  const serverOffsetMs = useMemo(
    () => computeServerOffsetMs(detailQuery.data?.server_now, detailQuery.dataUpdatedAt),
    [detailQuery.data?.server_now, detailQuery.dataUpdatedAt],
  );

  const activeChannels = watch
    ? [
        watch.notify_in_app ? "In-App" : null,
        watch.notify_push ? "Web Push" : null,
        watch.notify_email ? "Email" : null,
        watch.notify_sms ? "SMS" : null,
        watch.notify_telegram ? "Telegram" : null,
      ].filter((x): x is string => Boolean(x))
    : [];

  return (
    <AppShell>
      <div className="space-y-5">
        <Link
          to="/app"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#c4c7c5] hover:text-[#a8c7fa] transition"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Watches
        </Link>

        {detailQuery.isLoading ? (
          <div className="oneui-card h-48 animate-pulse" />
        ) : !watch ? (
          <div className="oneui-card p-8 text-center text-sm text-[#8e918f]">
            Watch not found.
          </div>
        ) : (
          <>
            <div className="oneui-card p-5 sm:p-6 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2 text-[11px]">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 font-semibold uppercase tracking-wide ${
                        STATUS_STYLES[watch.status] ?? STATUS_STYLES["ACTIVE"]
                      }`}
                    >
                      {watch.status}
                    </span>
                    <span className="rounded-full bg-[#232833] px-2.5 py-0.5 text-[#c4c7c5]">
                      {SOURCE_LABELS[watch.source_type] ?? watch.source_type}
                    </span>
                    <span className="rounded-full bg-[#232833] px-2.5 py-0.5 text-[#c4c7c5]">
                      {watch.category}
                    </span>
                    <span className="rounded-full bg-[#232833] px-2.5 py-0.5 text-[#c4c7c5]">
                      {formatInterval(watch.check_interval_sec)}
                    </span>
                    <span className="rounded-full bg-[#232833] px-2.5 py-0.5 text-[#c4c7c5]">
                      {watch.mode === "ONE_SHOT" ? "One-Shot" : "Recurring"}
                    </span>
                  </div>
                  <h1 className="mt-3 text-xl sm:text-2xl font-semibold text-[#f2f4f7]">
                    {watch.title}
                  </h1>
                  <p className="mt-1.5 text-sm text-[#c4c7c5]">{watch.condition_text}</p>

                  {watch.search_query && (
                    <p className="mt-2 text-xs text-[#8e918f]">
                      Query:{" "}
                      <span className="rounded-md bg-[#232833] px-2 py-0.5 text-[#e3e3e3]">
                        {watch.search_query}
                      </span>
                    </p>
                  )}
                  {watch.target_url && (
                    <a
                      href={watch.target_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-2 inline-flex items-center gap-1 text-xs text-[#a8c7fa] hover:underline break-all"
                    >
                      {watch.target_url}
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  {watch.status === "ACTIVE" && (
                    <button
                      type="button"
                      disabled={checkNowMutation.isPending}
                      onClick={() => checkNowMutation.mutate()}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[#232833] border border-[#323946] px-4 py-2 text-xs font-medium text-[#e3e3e3] hover:border-[#a8c7fa]/60 disabled:opacity-50 transition min-h-[40px]"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      {checkNowMutation.isPending ? "Checking..." : "Check now"}
                    </button>
                  )}
                  {(watch.status === "TRIGGERED" || watch.status === "EXPIRED") && (
                    <button
                      type="button"
                      disabled={keepWatchingMutation.isPending}
                      onClick={() => keepWatchingMutation.mutate()}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[#a8c7fa] px-4 py-2 text-xs font-semibold text-[#062e6f] hover:bg-[#8ab4f8] transition min-h-[40px]"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      Keep Watching
                    </button>
                  )}
                </div>
              </div>

              {feedback && (
                <p className="text-xs text-[#a8c7fa]">{feedback}</p>
              )}

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 border-t border-[#2b313c] pt-4 text-xs tabular-nums">
                <div>
                  <span className="text-[#8e918f]">Checks run</span>
                  <p className="mt-0.5 font-semibold text-[#e3e3e3]">
                    {watch.checks_run} ({detailQuery.data?.runs_total ?? runs.length} logged)
                  </p>
                </div>
                <div>
                  <span className="text-[#8e918f]">
                    {watch.status === "ACTIVE" ? "Next check" : "Last checked"}
                  </span>
                  <p className="mt-0.5 font-semibold text-[#a8c7fa]">
                    {watch.status === "ACTIVE"
                      ? formatCountdown(watch.next_check_at, serverOffsetMs, nowMs)
                      : formatRelativeTime(watch.last_checked_at)}
                  </p>
                </div>
                <div>
                  <span className="text-[#8e918f]">Lookback · Match bar</span>
                  <p className="mt-0.5 font-semibold text-[#e3e3e3]">
                    Last {watch.freshness_window_hrs}h · {Math.round(watch.confidence_threshold * 100)}%
                  </p>
                </div>
                <div>
                  <span className="text-[#8e918f]">Channels</span>
                  <p className="mt-0.5 font-semibold text-[#e3e3e3] truncate">
                    {activeChannels.length > 0 ? activeChannels.join(", ") : "None"}
                  </p>
                </div>
              </div>
            </div>

            <section className="oneui-card p-5 sm:p-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-base font-semibold text-[#e3e3e3]">
                  <Clock className="h-4 w-4 text-[#a8c7fa]" />
                  Audit Timeline
                </h2>
                <span className="text-xs text-[#8e918f] tabular-nums">
                  {detailQuery.data?.runs_total ?? runs.length} total runs
                </span>
              </div>

              {runs.length === 0 ? (
                <p className="mt-4 text-xs text-[#8e918f]">
                  No check runs recorded yet. Tap “Check now” or wait for the next scheduled check.
                </p>
              ) : (
                <div className="mt-4 space-y-3">
                  {runs.map((run) => {
                    const pill = OUTCOME_STYLE[run.outcome] ?? OUTCOME_STYLE["NO_CHANGE"];
                    return (
                      <div
                        key={run.id}
                        className="oneui-card-elevated p-4 space-y-2.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            <span className="text-[#8e918f] tabular-nums">
                              {new Date(run.checked_at).toLocaleString([], {
                                month: "short",
                                day: "numeric",
                                hour: "2-digit",
                                minute: "2-digit",
                              })}
                            </span>
                            <span
                              className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${pill}`}
                            >
                              {run.outcome}
                            </span>
                            {run.provider_name && (
                              <span className="rounded-full bg-[#1b1f27] border border-[#323946] px-2 py-0.5 text-[10px] text-[#c4c7c5]">
                                via {run.provider_name}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2.5 text-[11px] text-[#8e918f] tabular-nums">
                            {run.cache_hit && <span className="text-[#a8c7fa]">Shared result</span>}
                            <span>{run.llm_invoked ? "Checked closely" : "Nothing new"}</span>
                            {run.confidence !== null && (
                              <span className="inline-flex items-center gap-0.5 text-[#81c995]">
                                <CheckCircle2 className="h-3 w-3" />
                                {Math.round(run.confidence * 100)}%
                              </span>
                            )}
                            <span>{run.duration_ms}ms</span>
                          </div>
                        </div>

                        {run.note && (
                          <p className="text-[#c4c7c5] leading-relaxed">{run.note}</p>
                        )}

                        {run.sources.length > 0 && (
                          <div className="space-y-1.5 border-t border-[#323946] pt-2.5">
                            <p className="text-[10px] font-medium uppercase tracking-wider text-[#8e918f]">
                              Sources inspected ({run.sources.length})
                            </p>
                            {run.sources.map((src) => (
                              <div
                                key={`${run.id}-${src.url}`}
                                className="rounded-[12px] bg-[#161a21] px-3 py-2"
                              >
                                <a
                                  href={src.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 font-medium text-[#a8c7fa] hover:underline"
                                >
                                  <span className="line-clamp-1">{src.title}</span>
                                  <ExternalLink className="h-3 w-3 shrink-0" />
                                </a>
                                {src.snippet && (
                                  <p className="mt-0.5 text-[11px] text-[#8e918f] line-clamp-2">
                                    {src.snippet}
                                  </p>
                                )}
                                {src.published_at && (
                                  <p className="mt-0.5 text-[10px] text-[#6d7175] tabular-nums">
                                    Published: {new Date(src.published_at).toLocaleString()}
                                  </p>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </AppShell>
  );
}
