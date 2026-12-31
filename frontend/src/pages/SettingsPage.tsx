import { useMemo, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  BellRing,
  Check,
  CheckCircle2,
  Crown,
  Globe2,
  KeyRound,
  Mail,
  Phone,
  Save,
  ShieldCheck,
  Sparkles,
  UserRound,
  Zap,
} from "lucide-react";
import { z } from "zod";
import { AppShell } from "../components/AppShell";
import { apiRequest, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { SendOtpResponseSchema, UserProfileSchema } from "../lib/schemas";
import { getTimezoneOptions } from "../lib/time";

function QuotaBar({
  label,
  used,
  limit,
  accent = "bg-[#a8c7fa]",
}: {
  label: string;
  used: number;
  limit: number;
  accent?: string;
}) {
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="text-[#c4c7c5]">{label}</span>
        <span className="text-[#8e918f] tabular-nums">
          {used} / {limit}
        </span>
      </div>
      <div className="h-2 w-full rounded-full bg-[#2d3340] overflow-hidden">
        <div
          className={`h-full rounded-full ${accent} transition-all`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function SettingsPage() {
  const { user, authConfig, setUserProfile } = useAuth();
  const timezoneOptions = useMemo(() => {
    const list = getTimezoneOptions();
    if (user?.timezone && !list.includes(user.timezone)) {
      return [user.timezone, ...list];
    }
    return list;
  }, [user?.timezone]);

  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [timezone, setTimezone] = useState(user?.timezone ?? "Asia/Kolkata");
  const [telegramChatId, setTelegramChatId] = useState(user?.telegram_chat_id ?? "");
  const [byokSearch, setByokSearch] = useState("");
  const [byokLlm, setByokLlm] = useState("");

  // Phone verification / linking inside Settings
  const [phoneInput, setPhoneInput] = useState(user?.phone_number ?? "+91");
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [devOtpHint, setDevOtpHint] = useState<string | null>(null);
  const [phoneMsg, setPhoneMsg] = useState<string | null>(null);

  const [planMsg, setPlanMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const upgradeMutation = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/users/me/upgrade", UserProfileSchema, { method: "POST" }),
    onSuccess: (updated) => {
      setUserProfile(updated);
      setPlanMsg("WatchBell Pro activated! All limits upgraded 5×.");
    },
    onError: (err) => {
      setPlanMsg(err instanceof ApiError ? err.message : "Could not upgrade plan.");
    },
  });

  const downgradeMutation = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/users/me/downgrade", UserProfileSchema, { method: "POST" }),
    onSuccess: (updated) => {
      setUserProfile(updated);
      setPlanMsg("Switched back to Free plan (1× limits).");
    },
    onError: (err) => {
      setPlanMsg(err instanceof ApiError ? err.message : "Could not switch plan.");
    },
  });

  const saveMutation = useMutation({
    mutationFn: () =>
      apiRequest("/api/v1/users/me/preferences", UserProfileSchema, {
        method: "PATCH",
        body: {
          display_name: displayName.trim() || undefined,
          ...(email.trim() ? { email: email.trim() } : {}),
          timezone: timezone.trim() || "UTC",
          telegram_chat_id: telegramChatId.trim(),
          ...(byokSearch.trim() ? { byok_search_key: byokSearch.trim() } : {}),
          ...(byokLlm.trim() ? { byok_llm_key: byokLlm.trim() } : {}),
        },
      }),
    onSuccess: (updated) => {
      setByokSearch("");
      setByokLlm("");
      setUserProfile(updated);
      setStatusMsg("Profile and preferences saved.");
    },
    onError: (err) => {
      setStatusMsg(err instanceof ApiError ? err.message : "Failed to save preferences.");
    },
  });

  const handleSendPhoneOtp = async (): Promise<void> => {
    setPhoneMsg(null);
    try {
      const res = await apiRequest("/api/v1/auth/phone/link-send-otp", SendOtpResponseSchema, {
        method: "POST",
        body: { phone_number: phoneInput.trim() },
      });
      setPhoneInput(res.phone_number);
      setOtpSent(true);
      setDevOtpHint(res.dev_otp ?? null);
      setPhoneMsg(
        res.dev_otp
          ? `Local preview OTP: ${res.dev_otp} (mock SMS)`
          : `OTP sent to ${res.phone_number}`,
      );
    } catch (err) {
      setPhoneMsg(err instanceof ApiError ? err.message : "Could not send OTP.");
    }
  };

  const handleVerifyPhoneOtp = async (): Promise<void> => {
    setPhoneMsg(null);
    try {
      const updated = await apiRequest(
        "/api/v1/auth/phone/link-verify-otp",
        UserProfileSchema,
        {
          method: "POST",
          body: { phone_number: phoneInput.trim(), code: otpCode.trim() },
        },
      );
      setUserProfile(updated);
      setOtpSent(false);
      setOtpCode("");
      setDevOtpHint(null);
      setPhoneMsg("Phone verified! SMS alerts are now unlocked.");
    } catch (err) {
      setPhoneMsg(err instanceof ApiError ? err.message : "Invalid OTP.");
    }
  };

  const handleEnablePush = async (): Promise<void> => {
    try {
      if (!("Notification" in window) || !("serviceWorker" in navigator)) {
        setStatusMsg("Web Push is not supported in this browser.");
        return;
      }
      const perm = await Notification.requestPermission();
      if (perm !== "granted") {
        setStatusMsg("Notification permission was denied.");
        return;
      }
      const keyData = await apiRequest(
        "/api/v1/push/vapid-public-key",
        z.object({ public_key: z.string() }),
        { skipAuth: true },
      );
      if (!keyData.public_key) {
        setStatusMsg("Server VAPID keys are not configured yet (optional in local dev).");
        return;
      }
      const reg = await navigator.serviceWorker.register("/sw.js");
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: keyData.public_key,
      });
      await apiRequest(
        "/api/v1/push/subscribe",
        z.object({ status: z.string() }),
        { method: "POST", body: sub.toJSON() },
      );
      setStatusMsg("Web Push notifications enabled!");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not enable Web Push.");
    }
  };

  const handleSubmit = (e: FormEvent): void => {
    e.preventDefault();
    saveMutation.mutate();
  };

  const isPro = user?.plan_tier === "PRO";

  return (
    <AppShell>
      <div className="space-y-6 max-w-3xl">
        <div>
          <h1 className="text-2xl font-semibold text-[#f2f4f7]">Profile & Settings</h1>
          <p className="mt-1 text-sm text-[#c4c7c5]">
            Manage your email, phone number, timezone, and WatchBell Pro plan.
          </p>
        </div>

        {/* Dedicated Get Pro Subscription Card — ₹49/mo (5x limits) */}
        <section
          id="pro"
          className={`rounded-[28px] border p-5 sm:p-6 space-y-4 ${
            isPro
              ? "border-[#245334] bg-[#132a1c]/60"
              : "border-[#fdd663]/50 bg-gradient-to-br from-[#262218] to-[#1b1f27]"
          }`}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-3">
              <div
                className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-[15px] ${
                  isPro
                    ? "bg-[#81c995]/20 text-[#81c995]"
                    : "bg-[#fdd663]/20 text-[#fdd663]"
                }`}
              >
                <Crown className="h-5 w-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold text-[#f2f4f7]">
                    {isPro ? "WatchBell Pro Active" : "Get WatchBell Pro"}
                  </h2>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide ${
                      isPro
                        ? "bg-[#81c995] text-[#0c2d17]"
                        : "bg-[#fdd663] text-[#2b2100]"
                    }`}
                  >
                    {isPro ? "5× Unlocked" : "₹49 / month · 5× Limits"}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#c4c7c5]">
                  {isPro
                    ? "You have 5× quotas across active watches, searches, RSS/URL checks, LLM judge, and emails."
                    : "Upgrade to unlock 5× limits on every quota and 2-minute live polling."}
                </p>
              </div>
            </div>

            {isPro ? (
              <button
                type="button"
                disabled={downgradeMutation.isPending}
                onClick={() => downgradeMutation.mutate()}
                className="rounded-full border border-[#323946] bg-[#1b1f27] px-4 py-2 text-xs font-medium text-[#c4c7c5] hover:bg-[#232833] min-h-[40px]"
              >
                {downgradeMutation.isPending ? "Switching..." : "Switch to Free"}
              </button>
            ) : (
              <button
                type="button"
                disabled={upgradeMutation.isPending}
                onClick={() => upgradeMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#fdd663] px-5 py-2.5 text-xs font-bold text-[#2b2100] hover:brightness-110 disabled:opacity-50 transition min-h-[42px]"
              >
                <Zap className="h-3.5 w-3.5" />
                {upgradeMutation.isPending ? "Activating..." : "Upgrade · ₹49 / month"}
              </button>
            )}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 pt-1 text-xs">
            {[
              "25 active alerts (vs 5)",
              "50 web searches/day (vs 10)",
              "240 webpage checks/day (vs 48)",
              "75 smart checks/day (vs 15)",
              "50 alert emails/day (vs 10)",
              "Every 2 min & 30s refresh",
            ].map((perk) => (
              <div
                key={perk}
                className="flex items-center gap-1.5 rounded-[14px] bg-[#14171d]/70 px-3 py-2 text-[#e3e3e3]"
              >
                <Check className="h-3.5 w-3.5 text-[#81c995] shrink-0" />
                <span className="truncate">{perk}</span>
              </div>
            ))}
          </div>

          {!isPro && (
            <p className="text-[11px] text-[#8e918f]">
              Local preview mode simulates ₹49/month Razorpay/UPI checkout instantly so you can test 5× limits right away.
            </p>
          )}
          {planMsg && <p className="text-xs font-medium text-[#81c995]">{planMsg}</p>}
        </section>

        {/* Active Search / AI Provider Status Banner */}
        {authConfig && (
          <section className="oneui-card p-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-[14px] bg-[#2c2410] text-[#fdd663]">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <p className="text-sm font-semibold text-[#e3e3e3]">
                  Real-time Engine Status
                </p>
                <p className="text-xs text-[#c4c7c5]">
                  Search: <strong>{authConfig.search_provider}</strong> · LLM Judge:{" "}
                  <strong>{authConfig.llm_provider}</strong> · Email:{" "}
                  <strong>{authConfig.email_provider}</strong> · SMS:{" "}
                  <strong>{authConfig.sms_mode}</strong>
                </p>
              </div>
            </div>
            <span
              className={`rounded-full px-3 py-1 text-[11px] font-medium ${
                authConfig.search_provider === "mock"
                  ? "bg-[#2c2410] text-[#fdd663] border border-[#5a4a1b]"
                  : "bg-[#132a1c] text-[#81c995] border border-[#245334]"
              }`}
            >
              {authConfig.search_provider === "mock" ? "Simulated (Dev)" : "Live Internet"}
            </span>
          </section>
        )}

        {/* Phone Linking Card */}
        <section className="oneui-card p-5 sm:p-6 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-base font-semibold text-[#e3e3e3]">
              <Phone className="h-4 w-4 text-[#81c995]" />
              Phone Number (SMS Alerts)
            </h2>
            {user?.phone_verified && (
              <span className="inline-flex items-center gap-1 rounded-full bg-[#132a1c] px-2.5 py-0.5 text-[11px] font-medium text-[#81c995]">
                <CheckCircle2 className="h-3 w-3" />
                Verified
              </span>
            )}
          </div>

          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="tel"
              value={phoneInput}
              onChange={(e) => setPhoneInput(e.target.value)}
              placeholder="+91 98765 43210"
              className="oneui-input flex-1 px-3.5 py-2.5 text-sm tabular-nums"
            />
            <button
              type="button"
              onClick={() => void handleSendPhoneOtp()}
              className="rounded-full bg-[#232833] border border-[#323946] px-5 py-2.5 text-xs font-medium text-[#e3e3e3] hover:bg-[#2d3340] transition min-h-[42px]"
            >
              {otpSent ? "Resend OTP" : user?.phone_number ? "Change & Verify" : "Send OTP"}
            </button>
          </div>

          {otpSent && (
            <div className="flex gap-2">
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                placeholder={devOtpHint ? `Code (${devOtpHint})` : "6-digit OTP"}
                className="oneui-input flex-1 px-3.5 py-2.5 text-sm tracking-widest tabular-nums"
              />
              <button
                type="button"
                disabled={otpCode.length !== 6}
                onClick={() => void handleVerifyPhoneOtp()}
                className="rounded-full bg-[#81c995] px-5 py-2.5 text-xs font-semibold text-[#0c2d17] hover:brightness-110 disabled:opacity-50 transition min-h-[42px]"
              >
                Verify
              </button>
            </div>
          )}

          {phoneMsg && <p className="text-xs text-[#81c995]">{phoneMsg}</p>}
        </section>

        {/* Daily Quotas */}
        {user && (
          <section className="oneui-card p-5 sm:p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-base font-semibold text-[#e3e3e3]">
                <ShieldCheck className="h-4 w-4 text-[#81c995]" />
                Daily Usage ({user.plan_tier} Plan)
              </h2>
              <span className="text-xs text-[#8e918f]">
                Resets UTC ({user.quota.quota_reset_date})
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <QuotaBar
                label="Web searches"
                used={user.quota.daily_search_used}
                limit={user.quota.daily_search_limit}
                accent="bg-[#a8c7fa]"
              />
              <QuotaBar
                label="Webpage & feed checks"
                used={user.quota.daily_direct_used}
                limit={user.quota.daily_direct_limit}
                accent="bg-[#81c995]"
              />
              <QuotaBar
                label="Smart checks"
                used={user.quota.daily_llm_used}
                limit={user.quota.daily_llm_limit}
                accent="bg-[#c2e7ff]"
              />
              <QuotaBar
                label="Alert emails"
                used={user.quota.daily_email_used}
                limit={user.quota.daily_email_limit}
                accent="bg-[#fdd663]"
              />
            </div>

            <p className="text-xs text-[#8e918f] tabular-nums pt-1">
              Active watches: {user.active_watches_count} / {user.active_watches_limit}
            </p>
          </section>
        )}

        {/* Profile & BYOK Form */}
        <form onSubmit={handleSubmit} className="oneui-card p-5 sm:p-6 space-y-5">
          <h2 className="flex items-center gap-2 text-base font-semibold text-[#e3e3e3]">
            <KeyRound className="h-4 w-4 text-[#a8c7fa]" />
            Profile Details & Optional Own API Keys
          </h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="flex items-center gap-1.5 text-xs text-[#c4c7c5]">
                <UserRound className="h-3.5 w-3.5" />
                Display Name
              </label>
              <input
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
              />
            </div>

            <div>
              <label className="flex items-center gap-1.5 text-xs text-[#c4c7c5]">
                <Mail className="h-3.5 w-3.5" />
                Email Address
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
              />
            </div>

            <div>
              <label className="flex items-center gap-1.5 text-xs text-[#c4c7c5]">
                <Globe2 className="h-3.5 w-3.5 text-[#a8c7fa]" />
                Timezone
              </label>
              <select
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
              >
                {timezoneOptions.map((tz) => (
                  <option key={tz} value={tz}>
                    {tz === "Asia/Kolkata" ? "Asia/Kolkata (IST, UTC+5:30)" : tz}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-xs text-[#c4c7c5]">Telegram Chat ID (optional)</label>
              <input
                value={telegramChatId}
                onChange={(e) => setTelegramChatId(e.target.value)}
                placeholder="123456789"
                className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
              />
            </div>

            <div>
              <label className="text-xs text-[#c4c7c5]">
                Own Search Key (optional){" "}
                {user?.has_byok_search && (
                  <span className="text-[#81c995]">(Saved)</span>
                )}
              </label>
              <input
                type="password"
                value={byokSearch}
                onChange={(e) => setByokSearch(e.target.value)}
                placeholder="Tavily / Brave / Serper key"
                className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
              />
            </div>

            <div>
              <label className="text-xs text-[#c4c7c5]">
                Own Gemini Key (optional){" "}
                {user?.has_byok_llm && (
                  <span className="text-[#81c995]">(Saved)</span>
                )}
              </label>
              <input
                type="password"
                value={byokLlm}
                onChange={(e) => setByokLlm(e.target.value)}
                placeholder="Gemini API key"
                className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <button
              type="button"
              onClick={() => void handleEnablePush()}
              className="inline-flex items-center gap-2 rounded-full border border-[#323946] bg-[#232833] px-4 py-2.5 text-xs font-medium text-[#e3e3e3] hover:bg-[#2d3340] transition min-h-[42px]"
            >
              <BellRing className="h-4 w-4 text-[#a8c7fa]" />
              Enable Web Push
            </button>

            <button
              type="submit"
              disabled={saveMutation.isPending}
              className="inline-flex items-center gap-2 rounded-full bg-[#a8c7fa] px-6 py-2.5 text-xs font-semibold text-[#062e6f] hover:bg-[#8ab4f8] disabled:opacity-50 transition min-h-[42px]"
            >
              <Save className="h-4 w-4" />
              {saveMutation.isPending ? "Saving..." : "Save changes"}
            </button>
          </div>

          {statusMsg && <p className="text-xs text-[#a8c7fa]">{statusMsg}</p>}
        </form>
      </div>
    </AppShell>
  );
}
