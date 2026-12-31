import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion, useScroll, useTransform, AnimatePresence } from "framer-motion";
import {
  ArrowRight,
  BellRing,
  Check,
  CheckCircle2,
  Crown,
  Mic,
  Repeat,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Zap,
} from "lucide-react";
import { useAuth } from "../lib/auth";
import { WatchBellLogo } from "../components/WatchBellLogo";

const STORY_STEPS = [
  {
    id: "prompt",
    step: "01",
    label: "Type or speak it",
    title: "Tell WatchBell once — even in a long voice note.",
    detail:
      "Pick One-Time or Recurring, type or tap the mic, and describe what you're waiting for. Long notes are automatically summarized into a clear, simple alert plan.",
    badge: "Voice + Auto-summary",
    accent: "text-[#a8c7fa] bg-[#004a77]",
  },
  {
    id: "quiet",
    step: "02",
    label: "Checks quietly",
    title: "We watch the web in the background so you don't have to.",
    detail:
      "WatchBell checks trusted pages and live news on your schedule, and skips repeats automatically whenever nothing new has happened.",
    badge: "No noisy updates",
    accent: "text-[#81c995] bg-[#132a1c]",
  },
  {
    id: "verify",
    step: "03",
    label: "Double-checks first",
    title: "Every alert is checked against real, recent sources.",
    detail:
      "Old news from past years is filtered out automatically. You only get notified when the date, link, and exact wording match what actually happened.",
    badge: "Proof included",
    accent: "text-[#fdd663] bg-[#2c2410]",
  },
  {
    id: "notify",
    step: "04",
    label: "Pings once, then stops",
    title: "Get notified wherever you prefer — and relax.",
    detail:
      "Receive alerts in-app, by push, email, SMS, or Telegram. One-time alerts turn themselves off automatically so you never get spammed.",
    badge: "Auto-closes on match",
    accent: "text-[#c2e7ff] bg-[#182940]",
  },
];

const EXAMPLES = [
  {
    tag: "Sports · One-Time",
    prompt: "Remind me when Virat Kohli crosses 90 runs in today's match",
    detail: "Checks every 5 min · Stops automatically when matched",
    dot: "bg-[#a8c7fa]",
  },
  {
    tag: "Exams · One-Time",
    prompt: "Check every 24h if SSC CGL 2027 official notification is published",
    detail: "Checks once daily · Sends official link & quote",
    dot: "bg-[#81c995]",
  },
  {
    tag: "News · One-Time",
    prompt: "Let me know the decision once today's Federal Reserve meeting ends",
    detail: "Checks every 15 min · Verified headline only",
    dot: "bg-[#fdd663]",
  },
  {
    tag: "Tech · Recurring",
    prompt: "Alert me whenever OpenAI releases a new flagship model",
    detail: "Checks every 6h · Never repeats old launches",
    dot: "bg-[#81c995]",
  },
];

const PRO_COMPARE = [
  { feature: "Active Alerts", free: "5", pro: "25 (5×)" },
  { feature: "Daily Web Searches", free: "10 / day", pro: "50 / day (5×)" },
  { feature: "Daily Webpage Checks", free: "48 / day", pro: "240 / day (5×)" },
  { feature: "Daily Smart Checks", free: "15 / day", pro: "75 / day (5×)" },
  { feature: "Daily Alert Emails", free: "10 / day", pro: "50 / day (5×)" },
  { feature: "Fastest Check Speed", free: "Every 5 min", pro: "Every 2 min" },
  { feature: "Refresh Now Wait", free: "5 min", pro: "30 sec" },
];

export function LandingPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [activeStep, setActiveStep] = useState(0);
  const heroRef = useRef<HTMLDivElement | null>(null);
  const { scrollYProgress } = useScroll({
    target: heroRef,
    offset: ["start start", "end start"],
  });
  const heroImgY = useTransform(scrollYProgress, [0, 1], [0, 42]);
  const badgeFloatY = useTransform(scrollYProgress, [0, 1], [0, -28]);

  const currentStory = STORY_STEPS[activeStep] ?? STORY_STEPS[0]!;

  const handleChipClick = (prompt: string): void => {
    navigate(user ? "/app" : "/login", { state: { initialPrompt: prompt } });
  };

  return (
    <div className="min-h-screen bg-[#111318] text-[#e3e3e3] overflow-x-hidden">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-[#232833] bg-[#111318]/90 backdrop-blur-lg">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <WatchBellLogo size={34} />
          <div className="flex items-center gap-2 sm:gap-3">
            <a
              href="#how-it-works"
              className="hidden md:inline-block rounded-full px-3.5 py-1.5 text-sm text-[#c4c7c5] hover:bg-[#232833] hover:text-[#e3e3e3] transition"
            >
              How it works
            </a>
            <a
              href="#pricing"
              className="hidden md:inline-block rounded-full px-3.5 py-1.5 text-sm text-[#c4c7c5] hover:bg-[#232833] hover:text-[#e3e3e3] transition"
            >
              Pro · ₹49
            </a>
            {user ? (
              <Link
                to="/app"
                className="inline-flex items-center rounded-full bg-[#a8c7fa] px-5 py-2 text-sm font-semibold text-[#062e6f] hover:bg-[#8ab4f8] transition min-h-[40px]"
              >
                Open Watches
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="hidden sm:inline-flex items-center rounded-full px-4 py-2 text-sm font-medium text-[#c4c7c5] hover:bg-[#232833] hover:text-[#e3e3e3] transition"
                >
                  Sign in
                </Link>
                <Link
                  to="/login"
                  className="inline-flex items-center rounded-full bg-[#a8c7fa] px-4 sm:px-5 py-2 text-sm font-semibold text-[#062e6f] hover:bg-[#8ab4f8] transition min-h-[40px]"
                >
                  Get started
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* HERO */}
      <section ref={heroRef} className="relative mx-auto max-w-6xl px-4 pt-12 pb-16 sm:px-6 sm:pt-20 sm:pb-24">
        <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55 }}
            className="lg:col-span-6 text-center lg:text-left"
          >
            <motion.span
              initial={{ opacity: 0, scale: 0.94 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: 0.1 }}
              className="inline-flex items-center gap-2 rounded-full bg-[#1b1f27] border border-[#2b313c] px-4 py-1.5 text-xs font-medium text-[#c2e7ff]"
            >
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#81c995] opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-[#81c995]" />
              </span>
              Quiet until it actually happens
            </motion.span>

            <h1 className="mt-6 text-4xl font-semibold tracking-[-0.03em] text-[#f2f4f7] sm:text-5xl xl:text-6xl leading-[1.06]">
              Set it once.{" "}
              <span className="bg-gradient-to-r from-[#a8c7fa] via-[#c2e7ff] to-[#81c995] bg-clip-text text-transparent">
                Know the moment it happens.
              </span>
            </h1>

            <p className="mt-5 text-[15px] sm:text-lg text-[#c4c7c5] leading-relaxed max-w-xl mx-auto lg:mx-0">
              Stop refreshing live scores, exam portals, and news tabs. Tell WatchBell what you're
              waiting for — by typing or voice — and we'll ping you with real proof the moment it happens.
            </p>

            <div className="mt-8 flex flex-col sm:flex-row items-stretch sm:items-center justify-center lg:justify-start gap-3">
              <Link
                to={user ? "/app" : "/login"}
                className="inline-flex items-center justify-center gap-2 rounded-full bg-[#a8c7fa] px-7 py-3.5 text-sm font-semibold text-[#062e6f] hover:bg-[#8ab4f8] transition min-h-[50px]"
              >
                <Smartphone className="h-4 w-4" />
                Start with Phone or Google
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a
                href="#how-it-works"
                className="inline-flex items-center justify-center gap-2 rounded-full border border-[#323946] bg-[#1b1f27] px-6 py-3.5 text-sm font-medium text-[#e3e3e3] hover:bg-[#232833] transition min-h-[50px]"
              >
                See how it works
              </a>
            </div>

            <div className="mt-7 flex flex-wrap items-center justify-center lg:justify-start gap-4 text-xs text-[#8e918f]">
              <span className="inline-flex items-center gap-1.5">
                <BellRing className="h-3.5 w-3.5 text-[#a8c7fa]" /> One-Time or Recurring
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Mic className="h-3.5 w-3.5 text-[#81c995]" /> Voice-to-text ready
              </span>
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-[#fdd663]" /> Free + ₹49 Pro
              </span>
            </div>
          </motion.div>

          {/* Realistic Hero Photo + Floating Live Alert Cards */}
          <div className="lg:col-span-6 relative">
            <motion.div
              style={{ y: heroImgY }}
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.65, ease: "easeOut" }}
              className="relative overflow-hidden rounded-[32px] border border-[#2b313c] bg-[#1b1f27] shadow-[0_24px_80px_rgba(26,115,232,0.16)]"
            >
              <img
                src="/images/hero-radar.jpg"
                alt="Smartphone glowing softly with a WatchBell notification"
                className="h-[300px] sm:h-[380px] w-full object-cover"
              />
              <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#111318]/75 via-transparent to-transparent" />
            </motion.div>

            <motion.div
              style={{ y: badgeFloatY }}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: 0.35, duration: 0.5 }}
              className="hidden sm:flex items-center gap-3 absolute -bottom-5 -left-6 rounded-[20px] border border-[#323946] bg-[#1b1f27]/95 p-3.5 shadow-[0_14px_38px_rgba(0,0,0,0.6)] backdrop-blur-xl max-w-[265px]"
            >
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[14px] bg-[#132a1c] text-[#81c995]">
                <CheckCircle2 className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <p className="text-[11px] font-semibold text-[#81c995]">Just happened · Confirmed</p>
                <p className="text-xs font-medium text-[#f2f4f7] truncate">
                  Kohli reaches 88* in 34th over
                </p>
              </div>
            </motion.div>

            <motion.div
              animate={{ y: [0, -6, 0] }}
              transition={{ repeat: Infinity, duration: 4.5, ease: "easeInOut" }}
              className="hidden sm:inline-flex items-center gap-2 absolute -top-4 -right-3 rounded-full border border-[#3c4b66] bg-[#18202c]/95 px-4 py-2 text-xs font-medium text-[#c2e7ff] shadow-[0_10px_28px_rgba(0,0,0,0.45)] backdrop-blur-xl"
            >
              <Repeat className="h-3.5 w-3.5 text-[#81c995]" />
              Auto-stops when done
            </motion.div>
          </div>
        </div>
      </section>

      {/* CHAPTER 1: Interactive Storytelling */}
      <section
        id="how-it-works"
        className="mx-auto max-w-6xl px-4 py-14 sm:px-6 sm:py-20"
      >
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.2 }}
          className="text-center max-w-2xl mx-auto"
        >
          <span className="text-xs font-semibold uppercase tracking-widest text-[#a8c7fa]">
            How it works
          </span>
          <h2 className="mt-2.5 text-3xl sm:text-4xl font-semibold tracking-tight text-[#f2f4f7]">
            Peace of mind in four simple steps
          </h2>
          <p className="mt-3 text-sm sm:text-base text-[#c4c7c5]">
            No complicated setup. Just say what matters and go back to your day.
          </p>
        </motion.div>

        <div className="mt-10 grid grid-cols-1 gap-6 lg:grid-cols-12 items-center">
          <div className="lg:col-span-6 space-y-2.5">
            {STORY_STEPS.map((st, idx) => {
              const active = activeStep === idx;
              return (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => setActiveStep(idx)}
                  className={`w-full text-left rounded-[22px] border p-4 sm:p-5 transition ${
                    active
                      ? "border-[#a8c7fa]/60 bg-[#1c2330]"
                      : "border-[#2b313c] bg-[#1b1f27] hover:bg-[#212630]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-3">
                      <span
                        className={`flex h-8 w-8 items-center justify-center rounded-full text-xs font-bold tabular-nums ${
                          active ? "bg-[#a8c7fa] text-[#062e6f]" : "bg-[#2d3340] text-[#c4c7c5]"
                        }`}
                      >
                        {st.step}
                      </span>
                      <span className="text-sm font-semibold text-[#f2f4f7]">{st.label}</span>
                    </div>
                    <span className={`hidden sm:inline-block rounded-full px-2.5 py-0.5 text-[10px] font-medium ${st.accent}`}>
                      {st.badge}
                    </span>
                  </div>
                  <AnimatePresence initial={false}>
                    {active && (
                      <motion.div
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: "auto" }}
                        exit={{ opacity: 0, height: 0 }}
                        className="overflow-hidden"
                      >
                        <p className="mt-3 pl-11 text-sm font-medium text-[#e3e3e3]">
                          {st.title}
                        </p>
                        <p className="mt-1.5 pl-11 text-xs leading-relaxed text-[#c4c7c5]">
                          {st.detail}
                        </p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </button>
              );
            })}
          </div>

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.2 }}
            className="lg:col-span-6 space-y-4"
          >
            <div className="overflow-hidden rounded-[28px] border border-[#2b313c] bg-[#1b1f27] shadow-[0_18px_60px_rgba(0,0,0,0.45)]">
              <img
                src="/images/story-pipeline.jpg"
                alt="Relaxing with coffee at night while WatchBell monitors updates"
                className="h-[240px] sm:h-[320px] w-full object-cover object-top"
              />
            </div>
            <div className="oneui-card-elevated p-4 flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[12px] bg-[#004a77] text-[#c2e7ff]">
                  <Sparkles className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-[#f2f4f7] truncate">
                    Step {currentStory.step}: {currentStory.label}
                  </p>
                  <p className="text-[11px] text-[#8e918f] truncate">
                    {currentStory.badge}
                  </p>
                </div>
              </div>
              <CheckCircle2 className="h-4 w-4 text-[#81c995] shrink-0" />
            </div>
          </motion.div>
        </div>
      </section>

      {/* CHAPTER 2: Real-World Moments */}
      <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6 sm:py-20">
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-center">
          <motion.div
            initial={{ opacity: 0, x: -16 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true, amount: 0.25 }}
            className="lg:col-span-5"
          >
            <div className="overflow-hidden rounded-[28px] border border-[#2b313c] bg-[#1b1f27]">
              <img
                src="/images/story-moments.jpg"
                alt="Holding a smartphone outdoors under evening stadium lights"
                className="h-[240px] sm:h-[320px] w-full object-cover"
              />
            </div>
          </motion.div>

          <div className="lg:col-span-7 space-y-5">
            <div>
              <span className="text-xs font-semibold uppercase tracking-widest text-[#81c995]">
                Try an example
              </span>
              <h2 className="mt-2 text-3xl font-semibold tracking-tight text-[#f2f4f7]">
                Never miss a moment that matters
              </h2>
              <p className="mt-2 text-sm text-[#c4c7c5]">
                Tap any idea below to start watching right away.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {EXAMPLES.map((ex, idx) => (
                <motion.button
                  key={ex.prompt}
                  type="button"
                  initial={{ opacity: 0, y: 12 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.2 }}
                  transition={{ delay: idx * 0.05 }}
                  onClick={() => handleChipClick(ex.prompt)}
                  className="oneui-card p-5 text-left hover:bg-[#212630] hover:border-[#3c4454] transition group"
                >
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#a8c7fa]">
                    <span className={`h-2 w-2 rounded-full ${ex.dot}`} />
                    {ex.tag}
                  </span>
                  <p className="mt-2.5 text-sm font-medium text-[#e3e3e3] leading-snug">
                    “{ex.prompt}”
                  </p>
                  <p className="mt-2 text-[11px] text-[#8e918f]">{ex.detail}</p>
                </motion.button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* CHAPTER 3: Pricing */}
      <section id="pricing" className="mx-auto max-w-6xl px-4 py-14 sm:px-6 sm:py-24">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, amount: 0.2 }}
          className="text-center max-w-2xl mx-auto"
        >
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#2c2410] border border-[#6e5a20] px-3.5 py-1 text-xs font-semibold text-[#fdd663]">
            <Crown className="h-3.5 w-3.5" />
            Simple pricing
          </span>
          <h2 className="mt-4 text-3xl sm:text-4xl font-semibold tracking-tight text-[#f2f4f7]">
            Go Pro for <span className="text-[#fdd663]">₹49 / month</span>
          </h2>
          <p className="mt-3 text-sm sm:text-base text-[#c4c7c5]">
            Start free. Upgrade anytime for <strong className="text-[#f2f4f7]">5× more alerts & faster checks</strong>.
          </p>
        </motion.div>

        <div className="mt-10 grid grid-cols-1 gap-5 md:grid-cols-2 max-w-4xl mx-auto">
          <div className="oneui-card p-6 sm:p-8 flex flex-col justify-between">
            <div>
              <p className="text-sm font-semibold text-[#c4c7c5]">Free</p>
              <div className="mt-3 flex items-baseline gap-1">
                <span className="text-4xl font-bold text-[#f2f4f7] tabular-nums">₹0</span>
                <span className="text-sm text-[#8e918f]">/ month</span>
              </div>
              <p className="mt-2 text-xs text-[#8e918f]">
                Perfect for keeping an eye on a few important events.
              </p>

              <ul className="mt-6 space-y-3 text-xs text-[#c4c7c5]">
                {PRO_COMPARE.map((row) => (
                  <li key={row.feature} className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2">
                      <Check className="h-3.5 w-3.5 text-[#81c995]" />
                      {row.feature}
                    </span>
                    <span className="font-medium text-[#e3e3e3] tabular-nums">{row.free}</span>
                  </li>
                ))}
              </ul>
            </div>

            <Link
              to={user ? "/app" : "/login"}
              className="mt-8 inline-flex w-full items-center justify-center rounded-full border border-[#323946] bg-[#232833] py-3 text-sm font-medium text-[#e3e3e3] hover:bg-[#2d3340] transition min-h-[48px]"
            >
              {user ? "Open Watches" : "Start free"}
            </Link>
          </div>

          <div className="relative rounded-[28px] border-2 border-[#fdd663]/60 bg-gradient-to-b from-[#23211a] to-[#1b1f27] p-6 sm:p-8 flex flex-col justify-between shadow-[0_18px_50px_rgba(253,214,99,0.12)]">
            <span className="absolute -top-3.5 right-6 inline-flex items-center gap-1 rounded-full bg-[#fdd663] px-3.5 py-1 text-[11px] font-bold text-[#2b2100]">
              <Zap className="h-3 w-3" /> 5× MORE
            </span>

            <div>
              <p className="text-sm font-semibold text-[#fdd663]">WatchBell Pro</p>
              <div className="mt-3 flex items-baseline gap-1">
                <span className="text-4xl font-bold text-[#f2f4f7] tabular-nums">₹49</span>
                <span className="text-sm text-[#c4c7c5]">/ month</span>
              </div>
              <p className="mt-2 text-xs text-[#c4c7c5]">
                5× limits across everything with faster live updates.
              </p>

              <ul className="mt-6 space-y-3 text-xs text-[#e3e3e3]">
                {PRO_COMPARE.map((row) => (
                  <li key={row.feature} className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2">
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#fdd663]" />
                      {row.feature}
                    </span>
                    <span className="font-semibold text-[#fdd663] tabular-nums">{row.pro}</span>
                  </li>
                ))}
              </ul>
            </div>

            <Link
              to={user ? "/settings#pro" : "/login"}
              className="mt-8 inline-flex w-full items-center justify-center gap-2 rounded-full bg-[#fdd663] py-3 text-sm font-semibold text-[#2b2100] hover:brightness-110 transition min-h-[48px]"
            >
              <Crown className="h-4 w-4" />
              {user?.plan_tier === "PRO" ? "Manage Pro" : "Get Pro — ₹49 / month"}
            </Link>
          </div>
        </div>
      </section>

      <footer className="mx-auto max-w-6xl px-4 pb-10 pt-6 sm:px-6 flex flex-wrap items-center justify-between gap-3 border-t border-[#232833] text-xs text-[#8e918f]">
        <WatchBellLogo size={26} />
        <span>Phone + OTP · Google Sign-In · Private & secure</span>
      </footer>
    </div>
  );
}
