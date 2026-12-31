import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowLeft, CheckCircle2, Phone, ShieldCheck } from "lucide-react";
import { useAuth } from "../lib/auth";
import { apiRequest, ApiError } from "../lib/api";
import { AuthResponseSchema, SendOtpResponseSchema } from "../lib/schemas";
import { WatchBellLogo } from "../components/WatchBellLogo";

interface GoogleAccountsId {
  initialize: (cfg: {
    client_id: string;
    callback: (res: { credential?: string }) => void;
  }) => void;
  renderButton: (
    parent: HTMLElement,
    options: {
      theme?: "outline" | "filled_blue" | "filled_black";
      size?: "large" | "medium" | "small";
      shape?: "pill" | "rectangular";
      text?: "continue_with" | "signin_with";
      width?: number;
    },
  ) => void;
}

export function AuthPage() {
  const { authConfig, setSessionFromAuth, loginWithGoogleToken } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const statePrompt =
    (location.state as { initialPrompt?: string } | null)?.initialPrompt ?? "";

  const googleBtnRef = useRef<HTMLDivElement | null>(null);
  const [phone, setPhone] = useState("+91");
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  // Load real Google Identity Services SDK when GOOGLE_CLIENT_ID is configured
  useEffect(() => {
    const clientId = authConfig?.google_client_id;
    const container = googleBtnRef.current;
    if (!clientId || !container) return;

    const initGsi = (): void => {
      const win = window as unknown as {
        google?: { accounts?: { id?: GoogleAccountsId } };
      };
      const idApi = win.google?.accounts?.id;
      if (!idApi || !googleBtnRef.current) return;

      idApi.initialize({
        client_id: clientId,
        callback: (res) => {
          const cred = res.credential;
          if (!cred) {
            setError("Google Sign-In did not return a credential.");
            return;
          }
          setError(null);
          setBusy(true);
          void loginWithGoogleToken(cred)
            .then(() => navigate("/app", { state: { initialPrompt: statePrompt } }))
            .catch((err) => {
              setError(
                err instanceof ApiError ? err.message : "Google Sign-In verification failed.",
              );
            })
            .finally(() => setBusy(false));
        },
      });
      googleBtnRef.current.innerHTML = "";
      idApi.renderButton(googleBtnRef.current, {
        theme: "filled_black",
        size: "large",
        shape: "pill",
        text: "continue_with",
        width: 320,
      });
    };

    const existing = document.querySelector<HTMLScriptElement>(
      'script[src="https://accounts.google.com/gsi/client"]',
    );
    if (existing) {
      initGsi();
      return;
    }

    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = initGsi;
    document.head.appendChild(script);
  }, [authConfig?.google_client_id, loginWithGoogleToken, navigate, statePrompt]);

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
      setInfo(`6-digit verification code sent via SMS to ${res.phone_number}.`);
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
              Continue with Google or verify your phone number via SMS.
            </p>
          </div>

          {/* Real Google Identity Services Button */}
          <div className="mt-6 flex flex-col items-center">
            {authConfig?.google_enabled ? (
              <div ref={googleBtnRef} className="min-h-[44px] flex items-center justify-center" />
            ) : (
              <div className="w-full rounded-[16px] border border-[#5a4a1b] bg-[#2c2410] px-4 py-3 text-center text-xs text-[#fde9a8]">
                Google Sign-In requires <code className="font-mono">GOOGLE_CLIENT_ID</code> in <code className="font-mono">.env</code>.
              </div>
            )}
          </div>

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
                  {authConfig?.sms_enabled
                    ? "Include country code (10-digit numbers default to +91)."
                    : "SMS OTP requires Twilio credentials (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER) in .env."}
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
                  placeholder="••••••"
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
            Complete your email or phone anytime after login.
          </p>
        </div>
      </div>
    </div>
  );
}
