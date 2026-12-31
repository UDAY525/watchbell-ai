import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { motion, AnimatePresence } from "framer-motion";
import {
  AlertCircle,
  ArrowRight,
  BellRing,
  CheckCircle2,
  Clock,
  Globe,
  HelpCircle,
  Link as LinkIcon,
  Mic,
  MicOff,
  Repeat,
  Rss,
  Sparkles,
  X,
} from "lucide-react";
import { apiRequest, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  ParseWatchResponseSchema,
  WatchSchema,
  type CategoryType,
  type ParseWatchResponse,
  type SourceType,
  type WatchMode,
} from "../lib/schemas";
import { formatInterval } from "../lib/time";
import {
  NotifyChannelSelector,
  type NotifySelection,
} from "./NotifyChannelSelector";

interface SpeechRecognitionEventLike {
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [index: number]: { transcript: string };
    };
  };
}

interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

const EXAMPLE_PROMPTS = [
  {
    mode: "ONE_SHOT" as WatchMode,
    label: "Cricket · Kohli 90 runs",
    prompt: "Remind me when Virat Kohli crosses 90 runs in today's match",
  },
  {
    mode: "ONE_SHOT" as WatchMode,
    label: "Exam · SSC CGL 2027",
    prompt: "Check every 24h if SSC CGL 2027 official notification is published",
  },
  {
    mode: "ONE_SHOT" as WatchMode,
    label: "News · Fed decision",
    prompt: "Let me know the decision once today's Federal Reserve meeting ends",
  },
  {
    mode: "RECURRING" as WatchMode,
    label: "Tech · OpenAI launches",
    prompt: "Alert me whenever OpenAI releases a new flagship model",
  },
];

export function WatchCreator({
  onCreated,
  initialPrompt = "",
}: {
  onCreated?: () => void;
  initialPrompt?: string;
}) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [prompt, setPrompt] = useState(initialPrompt);
  const [mode, setMode] = useState<WatchMode>("ONE_SHOT");
  const [preview, setPreview] = useState<ParseWatchResponse | null>(null);
  const [title, setTitle] = useState("");
  const [condition, setCondition] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [targetUrl, setTargetUrl] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("WEB_SEARCH");
  const [category, setCategory] = useState<CategoryType>("GENERAL");
  const [intervalSec, setIntervalSec] = useState(900);
  const [ttlHours, setTtlHours] = useState(24);
  const [freshnessHrs, setFreshnessHrs] = useState(24);
  const [notify, setNotify] = useState<NotifySelection>({
    in_app: true,
    push: true,
    email: Boolean(user?.available_channels.email),
    sms: Boolean(user?.available_channels.sms),
    telegram: false,
  });
  const [listening, setListening] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    setNotify((prev) => ({
      ...prev,
      email: user.available_channels.email ? prev.email : false,
      sms: user.available_channels.sms ? prev.sms : false,
      telegram: user.available_channels.telegram ? prev.telegram : false,
    }));
  }, [user]);

  const toggleVoiceInput = (): void => {
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionLike;
      webkitSpeechRecognition?: new () => SpeechRecognitionLike;
    };
    const SpeechCtor = win.SpeechRecognition ?? win.webkitSpeechRecognition;
    if (!SpeechCtor) {
      setErrorMsg("Voice input isn't supported in this browser. Try Chrome, Edge, or Safari.");
      return;
    }

    setErrorMsg(null);
    const rec = new SpeechCtor();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = "en-IN";
    const baseText = prompt.trim();

    rec.onresult = (event) => {
      let finalChunk = "";
      let interimChunk = "";
      for (let i = 0; i < event.results.length; i += 1) {
        const res = event.results[i];
        const alt = res?.[0];
        if (!res || !alt) continue;
        if (res.isFinal) finalChunk += alt.transcript + " ";
        else interimChunk += alt.transcript;
      }
      const combined = [baseText, (finalChunk + interimChunk).trim()]
        .filter(Boolean)
        .join(" ")
        .slice(0, 2000);
      setPrompt(combined);
    };
    rec.onerror = () => {
      setListening(false);
      setErrorMsg("Could not capture audio. Please check microphone permission.");
    };
    rec.onend = () => {
      setListening(false);
    };

    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const parseMutation = useMutation({
    mutationFn: (text: string) =>
      apiRequest("/api/v1/watches/parse", ParseWatchResponseSchema, {
        method: "POST",
        body: { prompt: text },
      }),
    onSuccess: (data) => {
      setErrorMsg(null);
      setPreview(data);
      if (!data.needs_clarification) {
        setTitle(data.title);
        setCondition(data.condition_text);
        setSourceType(data.source_type);
        setSearchQuery(data.search_query ?? "");
        setTargetUrl(data.target_url ?? "");
        setCategory(data.category);
        setIntervalSec(data.check_interval_sec);
        setTtlHours(data.ttl_hours);
        setFreshnessHrs(data.freshness_window_hrs);
      }
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Could not understand that request.");
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/watches", WatchSchema, {
        method: "POST",
        body: {
          title: title.trim(),
          user_prompt: prompt.trim(),
          source_type: sourceType,
          search_query: sourceType === "WEB_SEARCH" ? searchQuery.trim() : null,
          target_url: sourceType !== "WEB_SEARCH" ? targetUrl.trim() : null,
          condition_text: condition.trim(),
          category,
          mode,
          check_interval_sec: intervalSec,
          freshness_window_hrs: freshnessHrs,
          ttl_hours: ttlHours,
          notify_email: notify.email,
          notify_sms: notify.sms,
          notify_push: notify.push,
          notify_in_app: notify.in_app,
          notify_telegram: notify.telegram,
        },
      }),
    onSuccess: () => {
      setPreview(null);
      setPrompt("");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["watches"] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
      onCreated?.();
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Could not create alert.");
    },
  });

  const triggerParse = (): void => {
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
    }
    if (prompt.trim().length < 2) return;
    parseMutation.mutate(prompt.trim());
  };

  const handleParse = (e: FormEvent): void => {
    e.preventDefault();
    triggerParse();
  };

  const handleTextareaKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>): void => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      triggerParse();
    }
  };

  const applySuggestion = (s: string, suggestedMode?: WatchMode): void => {
    setPrompt(s);
    if (suggestedMode) setMode(suggestedMode);
    parseMutation.mutate(s);
  };

  const SourceIcon =
    sourceType === "RSS_FEED" ? Rss : sourceType === "DIRECT_URL" ? LinkIcon : Globe;

  return (
    <section className="oneui-card p-5 sm:p-6 space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium text-[#a8c7fa]">
            <Sparkles className="h-3.5 w-3.5" />
            New WatchBell
          </div>
          <h2 className="mt-0.5 text-lg font-semibold text-[#f2f4f7]">
            What should I keep an eye on?
          </h2>
        </div>

        {/* Top-level One-Time vs Recurring toggle */}
        <div
          role="radiogroup"
          aria-label="Alert frequency mode"
          className="inline-flex w-full sm:w-auto rounded-full border border-[#323946] bg-[#14171d] p-1"
        >
          <button
            type="button"
            role="radio"
            aria-checked={mode === "ONE_SHOT"}
            onClick={() => setMode("ONE_SHOT")}
            className={`flex flex-1 sm:flex-none items-center justify-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold transition min-h-[38px] ${
              mode === "ONE_SHOT"
                ? "bg-[#a8c7fa] text-[#062e6f] shadow-sm"
                : "text-[#c4c7c5] hover:text-[#f2f4f7]"
            }`}
          >
            <BellRing className="h-3.5 w-3.5" />
            One-Time
          </button>
          <button
            type="button"
            role="radio"
            aria-checked={mode === "RECURRING"}
            onClick={() => setMode("RECURRING")}
            className={`flex flex-1 sm:flex-none items-center justify-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold transition min-h-[38px] ${
              mode === "RECURRING"
                ? "bg-[#81c995] text-[#0c2d17] shadow-sm"
                : "text-[#c4c7c5] hover:text-[#f2f4f7]"
            }`}
          >
            <Repeat className="h-3.5 w-3.5" />
            Recurring
          </button>
        </div>
      </div>

      <p className="text-xs text-[#8e918f]">
        {mode === "ONE_SHOT" ? (
          <>
            <strong className="text-[#a8c7fa]">One-Time:</strong> Notifies you once, then stops automatically.
          </>
        ) : (
          <>
            <strong className="text-[#81c995]">Recurring:</strong> Keeps watching for every new update without repeats.
          </>
        )}
      </p>

      <form onSubmit={handleParse} className="space-y-3">
        <div>
          <textarea
            rows={3}
            maxLength={2000}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={handleTextareaKeyDown}
            placeholder={
              mode === "ONE_SHOT"
                ? "Type or tap the mic to say what you want to know — e.g. Remind me when SSC CGL 2027 notification is released..."
                : "Type or tap the mic — e.g. Alert me whenever OpenAI releases a new model..."
            }
            className="oneui-input w-full resize-none px-4 py-3.5 text-sm leading-relaxed"
          />

          <div className="mt-2 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={toggleVoiceInput}
                aria-label={listening ? "Stop voice input" : "Start voice input"}
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-medium transition min-h-[40px] ${
                  listening
                    ? "bg-[#331918] border border-[#ff5252] text-[#f28b82] animate-pulse"
                    : "bg-[#232833] border border-[#323946] text-[#c4c7c5] hover:border-[#a8c7fa]/60 hover:text-[#e3e3e3]"
                }`}
              >
                {listening ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
                <span>{listening ? "Listening… tap to stop" : "Speak"}</span>
              </button>

              <span className="text-[11px] text-[#8e918f] tabular-nums">
                {prompt.length > 140
                  ? `${prompt.length} chars · will auto-summarize`
                  : `${prompt.length} / 2000`}
              </span>
            </div>

            <button
              type="submit"
              disabled={parseMutation.isPending || prompt.trim().length < 2}
              className="inline-flex w-full sm:w-auto items-center justify-center gap-2 rounded-full bg-[#a8c7fa] px-6 py-2.5 text-sm font-semibold text-[#062e6f] hover:bg-[#8ab4f8] disabled:opacity-50 transition whitespace-nowrap min-h-[44px]"
            >
              {parseMutation.isPending ? "Analyzing..." : "Preview plan"}
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>

        {!preview && (
          <div className="space-y-1.5 pt-1">
            <span className="text-[11px] font-medium text-[#8e918f]">Quick ideas</span>
            <div className="flex gap-2 overflow-x-auto no-scrollbar pb-0.5 sm:flex-wrap">
              {EXAMPLE_PROMPTS.map((ex) => (
                <button
                  key={ex.label}
                  type="button"
                  onClick={() => applySuggestion(ex.prompt, ex.mode)}
                  className="shrink-0 sm:shrink inline-flex items-center gap-1.5 rounded-full border border-[#2b313c] bg-[#232833] px-3.5 py-1.5 text-xs text-[#c4c7c5] hover:border-[#a8c7fa]/50 hover:text-[#e3e3e3] transition"
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      ex.mode === "ONE_SHOT" ? "bg-[#a8c7fa]" : "bg-[#81c995]"
                    }`}
                  />
                  {ex.label}
                </button>
              ))}
            </div>
          </div>
        )}
      </form>

      {errorMsg && (
        <div className="flex items-center gap-2 rounded-[16px] border border-[#612d2b] bg-[#331918] px-4 py-2.5 text-xs text-[#f28b82]">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      <AnimatePresence mode="wait">
        {preview?.needs_clarification && (
          <motion.div
            key="clarify"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            className="rounded-[20px] border border-[#5a4a1b] bg-[#2c2410] p-4"
          >
            <div className="flex items-start gap-2.5">
              <HelpCircle className="h-5 w-5 text-[#fdd663] shrink-0 mt-0.5" />
              <div className="flex-1">
                <p className="text-sm font-medium text-[#fde9a8]">
                  {preview.clarification_question}
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {preview.clarification_suggestions.map((sug) => (
                    <button
                      key={sug}
                      type="button"
                      onClick={() => applySuggestion(sug)}
                      className="rounded-full border border-[#705e28] bg-[#1b1f27] px-3.5 py-1.5 text-xs text-[#fde9a8] hover:bg-[#3a3015] transition"
                    >
                      {sug}
                    </button>
                  ))}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setPreview(null)}
                className="text-[#fdd663] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </motion.div>
        )}

        {preview && !preview.needs_clarification && (
          <motion.div
            key="plan"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            className="oneui-card-elevated p-4 sm:p-5 space-y-4"
          >
            {preview.was_summarized && (
              <div className="flex items-center gap-2 rounded-[14px] bg-[#004a77]/60 border border-[#1f6da0] px-3.5 py-2 text-xs text-[#c2e7ff]">
                <Sparkles className="h-3.5 w-3.5 shrink-0" />
                <span>
                  {preview.summary_note ??
                    "We summarized your long note into a clear, focused watch plan."}
                </span>
              </div>
            )}

            <div className="flex items-start justify-between gap-3">
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-3 py-0.5 text-[11px] font-semibold ${
                      mode === "ONE_SHOT"
                        ? "bg-[#a8c7fa]/20 text-[#a8c7fa] border border-[#a8c7fa]/40"
                        : "bg-[#132a1c] text-[#81c995] border border-[#245334]"
                    }`}
                  >
                    {mode === "ONE_SHOT" ? (
                      <>
                        <BellRing className="h-3 w-3" /> One-Time
                      </>
                    ) : (
                      <>
                        <Repeat className="h-3 w-3" /> Recurring
                      </>
                    )}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#004a77] px-3 py-0.5 text-[11px] font-medium text-[#c2e7ff]">
                    <SourceIcon className="h-3 w-3" />
                    {sourceType === "WEB_SEARCH"
                      ? "Web Search"
                      : sourceType === "RSS_FEED"
                        ? "Feed"
                        : "Webpage"}
                  </span>
                  <span className="rounded-full bg-[#2d3340] px-3 py-0.5 text-[11px] font-medium text-[#e3e3e3]">
                    {category}
                  </span>
                </div>
                {preview.quota_estimate && (
                  <p className="flex items-center gap-1.5 text-xs text-[#c4c7c5] tabular-nums">
                    <Clock className="h-3.5 w-3.5 text-[#a8c7fa]" />
                    {formatInterval(intervalSec)} · {preview.quota_estimate.cost_label}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setPreview(null)}
                className="flex h-8 w-8 items-center justify-center rounded-full text-[#8e918f] hover:bg-[#2d3340] hover:text-[#e3e3e3]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-[11px] font-medium text-[#8e918f]">Title</label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="text-[11px] font-medium text-[#8e918f]">
                  {sourceType === "WEB_SEARCH" ? "What to search" : "Website link"}
                </label>
                {sourceType === "WEB_SEARCH" ? (
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
                  />
                ) : (
                  <input
                    value={targetUrl}
                    onChange={(e) => setTargetUrl(e.target.value)}
                    placeholder="https://..."
                    className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
                  />
                )}
              </div>

              <div className="sm:col-span-2">
                <label className="text-[11px] font-medium text-[#8e918f]">
                  Notify me when
                </label>
                <textarea
                  rows={2}
                  value={condition}
                  onChange={(e) => setCondition(e.target.value)}
                  className="oneui-input mt-1 w-full resize-none px-3.5 py-2.5 text-sm leading-relaxed"
                />
              </div>

              <div>
                <label className="text-[11px] font-medium text-[#8e918f]">Check every</label>
                <select
                  value={intervalSec}
                  onChange={(e) => setIntervalSec(Number(e.target.value))}
                  className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
                >
                  <option value={300}>5 minutes (live events)</option>
                  <option value={600}>10 minutes</option>
                  <option value={900}>15 minutes</option>
                  <option value={1800}>30 minutes</option>
                  <option value={3600}>1 hour</option>
                  <option value={21600}>6 hours</option>
                  <option value={86400}>Once a day</option>
                </select>
              </div>

              <div>
                <label className="text-[11px] font-medium text-[#8e918f]">
                  Stop watching after (hours)
                </label>
                <input
                  type="number"
                  min={1}
                  max={preview.max_ttl_hours}
                  value={ttlHours}
                  onChange={(e) => setTtlHours(Number(e.target.value))}
                  className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm tabular-nums"
                />
              </div>
            </div>

            {user && (
              <NotifyChannelSelector
                value={notify}
                availability={user.available_channels}
                onChange={setNotify}
              />
            )}

            <div className="flex justify-end pt-1">
              <button
                type="button"
                disabled={createMutation.isPending}
                onClick={() => createMutation.mutate()}
                className="inline-flex w-full sm:w-auto items-center justify-center gap-2 rounded-full bg-[#81c995] px-6 py-3 text-sm font-semibold text-[#0c2d17] hover:brightness-110 disabled:opacity-50 transition min-h-[46px]"
              >
                <CheckCircle2 className="h-4 w-4" />
                {createMutation.isPending ? "Starting..." : "Start watching"}
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
