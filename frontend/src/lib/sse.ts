import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { API_BASE_URL, apiRequest } from "./api";
import { TicketResponseSchema } from "./schemas";

/**
 * Connects to WatchBell SSE stream using a 30s single-use ticket (never JWT in URL).
 * Invalidates TanStack Query caches on real-time watch/alert updates.
 */
export function useWatchBellEvents(enabled: boolean): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!enabled) return;
    let source: EventSource | null = null;
    let cancelled = false;
    let retryTimer: number | null = null;

    const connect = async (): Promise<void> => {
      try {
        const ticketData = await apiRequest(
          "/api/v1/events/ticket",
          TicketResponseSchema,
          { method: "POST" },
        );
        if (cancelled) return;
        const url = `${API_BASE_URL}/api/v1/events/stream?ticket=${encodeURIComponent(ticketData.ticket)}`;
        source = new EventSource(url);

        source.addEventListener("watch.checked", () => {
          void queryClient.invalidateQueries({ queryKey: ["watches"] });
          void queryClient.invalidateQueries({ queryKey: ["watch-detail"] });
          void queryClient.invalidateQueries({ queryKey: ["me"] });
        });
        source.addEventListener("watch.updated", () => {
          void queryClient.invalidateQueries({ queryKey: ["watches"] });
          void queryClient.invalidateQueries({ queryKey: ["watch-detail"] });
        });
        source.addEventListener("alert.created", () => {
          void queryClient.invalidateQueries({ queryKey: ["alerts"] });
          void queryClient.invalidateQueries({ queryKey: ["watches"] });
          void queryClient.invalidateQueries({ queryKey: ["me"] });
        });
        source.onerror = () => {
          source?.close();
          if (!cancelled) {
            retryTimer = window.setTimeout(() => {
              void connect();
            }, 15_000);
          }
        };
      } catch {
        if (!cancelled) {
          retryTimer = window.setTimeout(() => {
            void connect();
          }, 30_000);
        }
      }
    };

    void connect();

    return () => {
      cancelled = true;
      source?.close();
      if (retryTimer !== null) {
        window.clearTimeout(retryTimer);
      }
    };
  }, [enabled, queryClient]);
}
