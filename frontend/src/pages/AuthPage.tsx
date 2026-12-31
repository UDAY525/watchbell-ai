import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowLeft, CheckCircle2, Phone, ShieldCheck } from "lucide-react";
import { useAuth } from "../lib/auth";
import { apiRequest, ApiError } from "../lib/api";
import { AuthResponseSchema, SendOtpResponseSchema } from "../lib/schemas";
import { WatchBellLogo } from "../components/WatchBellLogo";

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.47c-.29 1.48-1.14 2.73-2.4 3.58v3h3.86c2.26-2.09 3.56-5.17 3.56-8.82z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.86-3c-1.08.72-2.45 1.16-4.07 1.16-3.13 0-5.78-2.11-6.73-4.96H1.29v3.09C3.26 21.3 7.31 24 12 24z"
      />
      <path
        fill="#FBBC05"
        d="M5.27 14.29c-.25-.72-.38-1.49-.38-2.29s.14-1.57.38-2.29V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.98-3.09z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.98 3.09c.95-2.85 3.6-4.96 6.73-4.96z"
      />
    </svg>
  );
}

export function AuthPage() {
  const { authConfig, setSessionFromAuth, loginWithGoogleDev } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const statePrompt =
    (location.state as { initialPrompt?: string } | null)?.initialPrompt ?? "";

  // Phone + OTP state
  const [phone, setPhone] = useState("+91");
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(null);

  // Dev Google picker state (only when google_dev_enabled == true)
  const [showGoogleModal, setShowGoogleModal] = useState(false);
  const [googleName, setGoogleName] = useState("Uday");
  const [googleEmail, setGoogleEmail] = useState("");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const handleSendOtp = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      const res = await apiRequest("/api/v1/auth/phone/send-otp", SendOtpResponseSchema, {
        method: "POST",
        body: { phone_number: phone.trim() },
        skipAuth: true,
      });
      setPhone(res.phone_number);
      setOtpSent(true);
      setDevOtp(res.dev_otp ?? null);
      setInfo(
        res.dev_otp
          ? `Local preview OTP: ${res.dev_otp} (mock SMS)`
          : `6-digit code sent to ${res.phone_number}`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send OTP.");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
      const data = await apiRequest("/api/v1/auth/phone/verify-otp", AuthResponseSchema, {
        method: "POST",
        body: { phone_number: phone.trim(), code: otpCode.trim(), timezone: tz },
        skipAuth: true,
      });
      setSessionFromAuth(data.access_token, data.user);
      navigate("/app", { state: { initialPrompt: statePrompt } });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid OTP code.");
    } finally {
      setBusy(false);
    }
  };

  const handleGoogleClick = (): void => {
    setError(null);
    if (authConfig?.google_dev_enabled) {
      setShowGoogleModal(true);
      return;
    }
    if (!authConfig?.google_client_id) {
      setError("Google Sign-In is not configured on this server yet.");
      return;
    }
    setError(
      "Use the configured Google Identity Services button with GOOGLE_CLIENT_ID.",
    );
  };

  const handleGoogleDevSubmit = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await loginWithGoogleDev(googleEmail.trim(), googleName.trim());
      setShowGoogleModal(false);
      navigate("/app", { state: { initialPrompt: statePrompt } });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Google sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#111318] text-[#e3e3e3] flex flex-col items-center justify-center p-4">
      <div className="w-full max-w-md space-y-4">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#8e918f] hover:text-[#e3e3e3] px-1"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to home
        </Link>

        <div className="oneui-card p-6 sm:p-8 shadow-[0_12px_40px_rgba(0,0,0,0.45)]">
          <div className="flex flex-col items-center text-center">
            <WatchBellLogo size={48} showWordmark={false} />
            <h1 className="mt-4 text-2xl font-semibold tracking-tight text-[#f2f4f7]">
              Sign in to WatchBell
            </h1>
            <p className="mt-1.5 text-sm text-[#c4c7c5]">
              Fast, passwordless sign-in with Phone OTP or Google.
            </p>
          </div>

          {/* Primary Google Sign-In button */}
          <button
            type="button"
            onClick={handleGoogleClick}
            className="mt-6 flex w-full items-center justify-center gap-3 rounded-full border border-[#3c4454] bg-[#232833] px-5 py-3 text-sm font-medium text-[#e3e3e3] hover:bg-[#2d3340] transition min-h-[48px]"
          >
            <GoogleIcon />
            <span>Continue with Google</span>
          </button>

          <div className="my-5 flex items-center gap-3">
            <div className="h-px flex-1 bg-[#2b313c]" />
            <span className="text-[11px] font-medium uppercase tracking-wider text-[#8e918f]">
              or Phone + OTP
            </span>
            <div className="h-px flex-1 bg-[#2b313c]" />
          </div>

          {!otpSent ? (
            <form onSubmit={(e) => void handleSendOtp(e)} className="space-y-4">
              <div>
                <label className="flex items-center gap-1.5 text-xs font-medium text-[#c4c7c5]">
                  <Phone className="h-3.5 w-3.5 text-[#a8c7fa]" />
                  Mobile Number
                </label>
                <input
                  type="tel"
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+91 98765 43210"
                  className="oneui-input mt-1.5 w-full px-4 py-3 text-[15px] tracking-wide tabular-nums min-h-[48px]"
                />
                <p className="mt-1.5 text-[11px] text-[#8e918f]">
                  Include country code (10-digit numbers default to +91).
                </p>
              </div>

              <button
                type="submit"
                disabled={busy || phone.replace(/\D/g, "").length < 8}
                className="w-full rounded-full bg-[#a8c7fa] py-3 text-sm font-semibold text-[#062e6f] hover:bg-[#8ab4f8] disabled:opacity-50 transition min-h-[48px]"
              >
                {busy ? "Sending code..." : "Send OTP"}
              </button>
            </form>
          ) : (
            <form onSubmit={(e) => void handleVerifyOtp(e)} className="space-y-4">
              <div>
                <div className="flex items-center justify-between">
                  <label className="text-xs font-medium text-[#c4c7c5]">
                    Enter 6-digit code sent to <strong className="text-[#e3e3e3]">{phone}</strong>
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setOtpSent(false);
                      setOtpCode("");
                      setInfo(null);
                    }}
                    className="text-xs text-[#a8c7fa] hover:underline"
                  >
                    Change
                  </button>
                </div>
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  autoFocus
                  required
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                  placeholder={devOtp ?? "••••••"}
                  className="oneui-input mt-2 w-full px-4 py-3 text-center text-xl font-semibold tracking-[0.4em] tabular-nums min-h-[52px]"
                />
              </div>

              <button
                type="submit"
                disabled={busy || otpCode.length !== 6}
                className="w-full rounded-full bg-[#a8c7fa] py-3 text-sm font-semibold text-[#062e6f] hover:bg-[#8ab4f8] disabled:opacity-50 transition min-h-[48px]"
              >
                {busy ? "Verifying..." : "Verify & Continue"}
              </button>
            </form>
          )}

          {info && (
            <div className="mt-4 flex items-center gap-2 rounded-[16px] bg-[#132a1c] border border-[#245334] px-3.5 py-2.5 text-xs text-[#81c995]">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{info}</span>
            </div>
          )}

          {error && (
            <div className="mt-4 flex items-center gap-2 rounded-[16px] bg-[#331918] border border-[#612d2b] px-3.5 py-2.5 text-xs text-[#f28b82]">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <p className="mt-5 flex items-center justify-center gap-1.5 text-[11px] text-[#8e918f]">
            <ShieldCheck className="h-3.5 w-3.5 text-[#81c995]" />
            You can add your email or phone after login in Complete Profile.
          </p>
        </div>
      </div>

      {/* Local Preview Google Account Picker Modal */}
      {showGoogleModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="oneui-card w-full max-w-sm p-6 space-y-4">
            <div className="flex items-center gap-2.5">
              <GoogleIcon />
              <div>
                <h2 className="text-base font-semibold text-[#e3e3e3]">
                  Google Sign-In (Local Preview)
                </h2>
                <p className="text-[11px] text-[#8e918f]">
                  Simulates Google OAuth while GOOGLE_CLIENT_ID is unset.
                </p>
              </div>
            </div>
            <form onSubmit={(e) => void handleGoogleDevSubmit(e)} className="space-y-3">
              <div>
                <label className="text-xs text-[#c4c7c5]">Name</label>
                <input
                  required
                  value={googleName}
                  onChange={(e) => setGoogleName(e.target.value)}
                  className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="text-xs text-[#c4c7c5]">Google Email</label>
                <input
                  type="email"
                  required
                  value={googleEmail}
                  onChange={(e) => setGoogleEmail(e.target.value)}
                  placeholder="you@gmail.com"
                  className="oneui-input mt-1 w-full px-3.5 py-2.5 text-sm"
                />
              </div>
              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowGoogleModal(false)}
                  className="flex-1 rounded-full border border-[#323946] py-2.5 text-xs font-medium text-[#c4c7c5] hover:bg-[#232833]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  className="flex-1 rounded-full bg-[#a8c7fa] py-2.5 text-xs font-semibold text-[#062e6f] hover:bg-[#8ab4f8] disabled:opacity-50"
                >
                  {busy ? "Signing in..." : "Continue"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
