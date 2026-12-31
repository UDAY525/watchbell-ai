import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check, ExternalLink, RotateCcw, ShieldCheck } from "lucide-react";
import { AppShell } from "../components/AppShell";
import { apiRequest } from "../lib/api";
import { AlertListResponseSchema, AlertSchema } from "../lib/schemas";

export function AlertsPage() {
  const queryClient = useQueryClient();

  const alertsQuery = useQuery({
    queryKey: ["alerts"],
    queryFn: () => apiRequest("/api/v1/alerts", AlertListResponseSchema),
    refetchInterval: 30_000,
  });

  const actionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "keep" | "dismiss" }) =>
      apiRequest(`/api/v1/alerts/${id}/action?action=${action}`, AlertSchema, {
        method: "POST",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["watches"] });
    },
  });

  const alerts = alertsQuery.data?.items ?? [];

  return (
    <AppShell>
      <div className="space-y-5">
        <div>
          <h1 className="text-2xl font-semibold text-[#f2f4f7]">Alerts Inbox</h1>
          <p className="mt-1 text-sm text-[#c4c7c5]">
            Every triggered alert is checked against a live URL, publication timestamp, and exact quote.
          </p>
        </div>

        {alertsQuery.isLoading ? (
          <div className="space-y-3">
            {[1, 2].map((n) => (
              <div key={n} className="oneui-card h-36 animate-pulse" />
            ))}
          </div>
        ) : alerts.length === 0 ? (
          <div className="oneui-card p-12 text-center">
            <Bell className="mx-auto h-8 w-8 text-[#5f6570]" />
            <p className="mt-3 text-sm font-medium text-[#e3e3e3]">No verified alerts yet</p>
            <p className="mt-1 text-xs text-[#8e918f]">
              When one of your watches matches with verified proof, it appears here.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {alerts.map((alert) => {
              const pct = Math.round(alert.confidence * 100);
              return (
                <article key={alert.id} className="oneui-card p-5 sm:p-6 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#132a1c] border border-[#245334] px-2.5 py-0.5 text-xs font-semibold text-[#81c995] tabular-nums">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        {pct}% verified
                      </span>
                      {alert.watch_closed && (
                        <span className="rounded-full bg-[#232833] px-2.5 py-0.5 text-[11px] text-[#c4c7c5]">
                          Auto-closed
                        </span>
                      )}
                      {alert.user_action && (
                        <span className="rounded-full bg-[#004a77] px-2.5 py-0.5 text-[11px] text-[#c2e7ff]">
                          {alert.user_action === "KEEP_WATCHING" ? "Kept watching" : "Archived"}
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-[#8e918f] tabular-nums">
                      {new Date(alert.triggered_at).toLocaleString()}
                    </span>
                  </div>

                  <div>
                    <h2 className="text-lg font-semibold text-[#f2f4f7]">{alert.headline}</h2>
                    <p className="mt-1.5 text-sm text-[#c4c7c5] leading-relaxed">{alert.summary}</p>
                  </div>

                  <blockquote className="rounded-[16px] border-l-4 border-[#a8c7fa] bg-[#14171d] px-4 py-3 text-xs italic text-[#c4c7c5]">
                    “{alert.evidence_quote}”
                  </blockquote>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <a
                      href={alert.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-[#a8c7fa] hover:underline"
                    >
                      View verified source
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>

                    {!alert.user_action && (
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={actionMutation.isPending}
                          onClick={() => actionMutation.mutate({ id: alert.id, action: "keep" })}
                          className="inline-flex items-center gap-1.5 rounded-full bg-[#a8c7fa] px-4 py-2 text-xs font-semibold text-[#062e6f] hover:bg-[#8ab4f8] transition min-h-[38px]"
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Keep Watching
                        </button>
                        <button
                          type="button"
                          disabled={actionMutation.isPending}
                          onClick={() =>
                            actionMutation.mutate({ id: alert.id, action: "dismiss" })
                          }
                          className="inline-flex items-center gap-1.5 rounded-full border border-[#323946] bg-[#232833] px-4 py-2 text-xs font-medium text-[#e3e3e3] hover:bg-[#2d3340] transition min-h-[38px]"
                        >
                          <Check className="h-3.5 w-3.5" />
                          Archive
                        </button>
                      </div>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
