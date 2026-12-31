import { useState, type FormEvent } from "react";
import { CheckCircle2, Mail, Phone, UserRound, X } from "lucide-react";
import { apiRequest, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { SendOtpResponseSchema, UserProfileSchema } from "../lib/schemas";

export function CompleteProfileCard() {
  const { user, setUserProfile } = useAuth();
  const [displayName, setDisplayName] = useState(
    user && !user.display_name.startsWith("User ") ? user.display_name : "",
  );
  const [email, setEmail] = useState(user?.email ?? "");
  const [phone, setPhone] = useState(user?.phone_number ?? "");
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [devOtpHint, setDevOtpHint] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  if (!user || !user.needs_profile_completion) {
    return null;
  }

  const missingEmail = !user.email;
  const missingPhone = !user.phone_number;

  const handleDismiss = async (): Promise<void> => {
    try {
      const updated = await apiRequest("/api/v1/users/me/preferences", UserProfileSchema, {
        method: "PATCH",
        body: { profile_prompt_dismissed: true },
      });
      setUserProfile(updated);
    } catch {
      // ignore
    }
  };

  const handleSaveDetails = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const payload: Record<string, unknown> = {};
      if (displayName.trim()) payload["display_name"] = displayName.trim();
      if (missingEmail && email.trim()) payload["email"] = email.trim();
      if (Object.keys(payload).length > 0) {
        const updated = await apiRequest("/api/v1/users/me/preferences", UserProfileSchema, {
          method: "PATCH",
          body: payload,
        });
        setUserProfile(updated);
        setMsg("Profile details saved.");
      }
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Could not save profile.");
    } finally {
      setBusy(false);
    }
  };

  const handleSendPhoneOtp = async (): Promise<void> => {
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const res = await apiRequest("/api/v1/auth/phone/link-send-otp", SendOtpResponseSchema, {
        method: "POST",
        body: { phone_number: phone.trim() },
      });
      setPhone(res.phone_number);
      setOtpSent(true);
      setDevOtpHint(res.dev_otp ?? null);
      setMsg(
        res.dev_otp
          ? `Dev OTP sent (mock SMS): ${res.dev_otp}`
          : `Verification code sent to ${res.phone_number}.`,
      );
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Could not send OTP.");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyPhoneOtp = async (): Promise<void> => {
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const updated = await apiRequest(
        "/api/v1/auth/phone/link-verify-otp",
        UserProfileSchema,
        {
          method: "POST",
          body: { phone_number: phone.trim(), code: otpCode.trim() },
        },
      );
      setUserProfile(updated);
      setOtpSent(false);
      setOtpCode("");
      setDevOtpHint(null);
      setMsg("Phone verified! SMS alerts are now unlocked.");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Invalid OTP.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="oneui-card p-5 sm:p-6 border-[#3c4b66] bg-[#18202c]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#004a77] px-3 py-0.5 text-[11px] font-medium text-[#c2e7ff]">
            Complete your profile
          </span>
          <h2 className="mt-2.5 text-lg font-semibold text-[#e3e3e3]">
            Unlock all notification channels
          </h2>
          <p className="mt-1 text-xs text-[#c4c7c5]">
            {missingEmail && missingPhone
              ? "Add your name, email, and phone number to receive alerts everywhere."
              : missingEmail
                ? "You signed in with Phone. Add an email to unlock cited email alerts & 1-click links."
                : "You signed in with Google. Add & verify your phone number to unlock SMS alerts."}
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleDismiss()}
          title="Remind me later"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[#8e918f] hover:bg-[#232833] hover:text-[#e3e3e3] transition"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        {(missingEmail || user.missing_fields.includes("display_name")) && (
          <form onSubmit={(e) => void handleSaveDetails(e)} className="space-y-3">
            {user.missing_fields.includes("display_name") && (
              <div>
                <label className="flex items-center gap-1.5 text-xs font-medium text-[#c4c7c5]">
                  <UserRound className="h-3.5 w-3.5 text-[#a8c7fa]" />
                  Display name
                </label>
                <input
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Your name"
                  className="oneui-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                />
              </div>
            )}
            {missingEmail && (
              <div>
                <label className="flex items-center gap-1.5 text-xs font-medium text-[#c4c7c5]">
                  <Mail className="h-3.5 w-3.5 text-[#a8c7fa]" />
                  Email address
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="oneui-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                />
              </div>
            )}
            <button
              type="submit"
              disabled={busy}
              className="rounded-full bg-[#a8c7fa] px-5 py-2 text-xs font-semibold text-[#062e6f] hover:bg-[#8ab4f8] disabled:opacity-50 transition min-h-[40px]"
            >
              Save details
            </button>
          </form>
        )}

        {missingPhone && (
          <div className="space-y-3">
            <label className="flex items-center gap-1.5 text-xs font-medium text-[#c4c7c5]">
              <Phone className="h-3.5 w-3.5 text-[#81c995]" />
              Phone number (for SMS alerts)
            </label>
            <div className="flex gap-2">
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 98765 43210"
                className="oneui-input flex-1 px-3.5 py-2.5 text-sm"
              />
              <button
                type="button"
                disabled={busy || phone.trim().length < 8}
                onClick={() => void handleSendPhoneOtp()}
                className="rounded-full bg-[#232833] border border-[#323946] px-4 py-2 text-xs font-medium text-[#e3e3e3] hover:bg-[#2d3340] disabled:opacity-50 transition whitespace-nowrap min-h-[42px]"
              >
                {otpSent ? "Resend" : "Send OTP"}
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
                  disabled={busy || otpCode.length !== 6}
                  onClick={() => void handleVerifyPhoneOtp()}
                  className="rounded-full bg-[#81c995] px-4 py-2 text-xs font-semibold text-[#0c2d17] hover:brightness-110 disabled:opacity-50 transition whitespace-nowrap min-h-[42px]"
                >
                  Verify
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {(msg || err) && (
        <p
          className={`mt-3 flex items-center gap-1.5 text-xs ${
            err ? "text-[#f28b82]" : "text-[#81c995]"
          }`}
        >
          {!err && <CheckCircle2 className="h-3.5 w-3.5" />}
          {err ?? msg}
        </p>
      )}
    </section>
  );
}
