# WatchBell — Natural-Language Web Event Watcher
> **Product & Technical Specification (v1.0 — Python Backend Edition)**  
> **Tagline:** *"Set it once. Know the moment it happens."*  
> **Root Folder:** `C:\Projects\PythonAIProjects\watchbell-ai`  
> **GitHub Repository:** https://github.com/UDAY525/watchbell-ai.git  
> **Stack:** Python 3.12 · FastAPI · SQLAlchemy 2.0 (Async) · Alembic · PostgreSQL 16 (Neon) · Redis 7 (Upstash) · React 19 (TypeScript Strict, Vite, Tailwind v4)  
> **Hosting Target:** $0 Free-Tier Stack (Cloudflare Pages · Render Free · Neon · Upstash · Resend HTTPS API · cron-job.org)

---

## 0. Instructions for AI Coding Agent (New Chat Bootstrap)

1. **Strict Phase Execution:** Build **Phase 1 (Docker Compose + FastAPI + Alembic + Worker + Pytest)** completely first. Verify `/docs` (OpenAPI), `/health`, and passing automated tests for **every edge case in Section 8** before scaffolding frontend pages.
2. **Zero Schema Drift:** Never use `Base.metadata.create_all()` in app startup or prod. Every table, constraint, index, and enum must live in versioned **Alembic** migrations (`backend/alembic/versions/`).
3. **Server-Authoritative Everything:** All scheduling, quota enforcement, fingerprint dedup, confidence gating, URL anti-hallucination checks, and token rotations happen server-side. Never trust client timestamps or client-supplied `user_id`.
4. **Strict Frontend Typing:** TypeScript `"strict": true` + `"exactOptionalPropertyTypes": true`, **Zod** runtime validation on every form/API payload, **pnpm** as package manager (include `pnpm-workspace.yaml` with `onlyBuiltDependencies: [esbuild]` for pnpm 11+).
5. **Apply Section 9 (Lessons Learned) From Day 1:** Every pitfall listed in Section 9 actually bit us in our previous Spring Boot + React + Render/Neon/Upstash/Cloudflare deployment. Design around them up front.

---

## 1. Strategic Context: Why Separate From Cadence

- **Opposite psychology:** Cadence helps users *block distractions* for calm deep work; WatchBell monitors *external real-world events* (live cricket scores, exam releases, political breaking news, meeting conclusions).
- **10× broader audience:** Sports fans, students/exam aspirants (SSC/UPSC/JEE), job seekers, investors, journalists, and tech followers.
- **Different unit economics:** WatchBell incurs **variable API cost per check** (search API + LLM judge), requiring strict per-user quotas, shared-topic caching, and zero-LLM fingerprint gates.
- **Why Python for the backend:**
  - **Tiny RAM footprint:** FastAPI + Uvicorn uses **~80–130 MB RSS** (vs. 350–450 MB for Spring Boot JVM), so it runs comfortably on **Render Free (512 MB RAM)** with fast ~3–5s cold starts!
  - **Best-in-class AI & scraping ecosystem:** Official SDKs for Gemini, Tavily, Brave, plus `httpx`, `feedparser` (RSS), `trafilatura` / `beautifulsoup4` (HTML extraction), and `pywebpush` (VAPID Web Push).
  - **Optional future bridge:** A simple webhook action can later post triggered WatchBell alerts into a user's Cadence standup draft.

---

## 2. Core User Flows & Product Examples

### Example Watches
1. **Live Sports (Short Burst + Mandatory TTL):**  
   *"Remind me when Virat Kohli is near 90 runs in today's match"*  
   → Mode: `ONE_SHOT`, Interval: `5m` (or `2m` burst with cap), Expires: `8h`, Freshness: `6h`, Condition: `score >= 85 in today's ongoing match`.
2. **Exam / Job Notification (Zero-Cost Friendly Daily Check):**  
   *"Check every 24h if SSC CGL 2027 official notification is published"*  
   → Mode: `ONE_SHOT`, Interval: `24h`, Expires: `90d`, Source Type: `DIRECT_URL` (official portal HTML/RSS — **$0 search API cost!**) or `WEB_SEARCH`.
3. **Meeting / Breaking News Outcome (Medium Cadence):**  
   *"Let me know the decision once today's Federal Reserve meeting ends"*  
   → Mode: `ONE_SHOT`, Interval: `15m`, Expires: `24h`, Freshness: `12h`.
4. **Recurring Monitor (Opt-in):**  
   *"Alert me whenever OpenAI releases a new flagship model"*  
   → Mode: `RECURRING`, Interval: `6h`, Cooldown: `24h`, preserves seen article hashes so it never re-alerts on the same launch.

### 2.1 Magic One-Sentence Creation Flow
1. User enters a single sentence: *"Remind me when Virat Kohli crosses 90 runs"*.
2. `POST /api/v1/watches/parse` uses a fast LLM (Gemini Flash-Lite) to return an **editable preview card**:
   - Title, Search Query, Exact Match Condition, Category (`SPORTS | EXAMS | NEWS | MEETINGS | PRICE | GENERAL`)
   - Source Strategy (`WEB_SEARCH` vs `RSS_FEED` vs `DIRECT_URL` — direct/RSS saves search quota!)
   - Check Interval (with clear quota estimate: *"Uses ~12 of your 20 daily checks"*)
   - Behavior: **`ONE_SHOT` (auto-close on match — default)** vs `RECURRING`
   - Mandatory Expiry TTL (`expires_at`)
   - Freshness Window (`freshness_window_hrs`)
   - Ambiguity check: if prompt is vague (*"Tell me when the match happens"*), return `needs_clarification: true` with 2–3 clickable suggestion chips.
3. User clicks **Start Watching** → runs initial sanity check (unless suppressed) and schedules `next_check_at`.

### 2.2 Notification & "Keep Watching?" Loop (Core Retention Mechanic)
When a match is verified:
1. If `ONE_SHOT`, watch immediately transitions `ACTIVE → TRIGGERED` (stops polling automatically!).
2. User receives a rich, cited notification across enabled channels (In-App SSE, Email via Resend HTTPS API, Web Push, Telegram in Phase 3):
   - **What happened:** Clear 1–2 sentence summary
   - **Evidence quote:** Exact snippet copied from the fetched page/result
   - **Clickable source URL** + checked timestamp
   - **Confidence badge** (e.g., `94%`)
   - **Closing line:** *"This watch is now closed automatically. Want me to keep looking for this event next time too?"*
   - **Two 1-click actions** (in-app buttons + signed single-use links in email, no login friction):
     - **`Keep Watching`** → Re-arms watch as `RECURRING` (or extends window), keeps `watch_seen_sources` hashes so it won't spam the same event again.
     - **`Done / Archive`** → Marks archived.

### 2.3 Key UI Screens
- **Landing Page (`/`):** Hero with live example chips (*Cricket milestone*, *Exam release*, *Fed decision*), cost/noise-free explanation, "How it works" 3 steps, Sign in / Get started.
- **Create Watch Modal / Hero Bar:** One-sentence prompt → live editable preview showing **estimated daily quota cost** before saving!
- **Active Watches Board:** Status badge, live `Next check in 4m 12s` countdown (client clock-offset synced), source mode pill (`RSS · Free`, `URL · Free`, `Search`), checks run counter, pause/resume/check-now/delete.
- **Alerts Inbox:** Matched events with evidence quote, clickable source link, confidence score, **Keep Watching** / **Archive** actions.
- **Per-Watch Audit Timeline:** Transparent log — e.g., *"14:10 · Fetched 6 results · Unchanged (LLM skipped, $0)"*, *"14:15 · New result · Verified match (93%)"*.
- **Quota & Usage Meter:** Shows daily checks used (`8 / 20`), search-backed checks vs free RSS/URL checks, active watches (`2 / 5`).

---

## 3. Practical Rate Limits & Cost-Effectiveness Reality Check

### 3.1 Real Free-Tier Provider Limits (Why Naive Polling Fails!)
| Provider | Free Tier Limit | What Happens If Naive |
|---|---|---|
| **Tavily Search API** | **1,000 searches / month** (~33/day total!) | **1 single user** polling every 2 min burns **720 searches in 1 day** (72% of your entire app's monthly quota!) |
| **Brave Search API** | ~2,000 queries / month (~66/day total) | Same problem — 2 live watches kill the whole month |
| **Serper.dev** | 2,500 one-time free credits | Gone in 3 days if unthrottled |
| **Gemini 2.5 Flash-Lite** | Free tier rate-limited (RPM/RPD, check Google AI Studio) | Easily fine **if** gated by fingerprint dedup! |
| **Resend Free (HTTPS API)** | **100 emails/day, 3,000/month** | Safe if alerts are verified + deduplicated + capped |
| **Upstash Redis Free** | **500,000 commands/month** | Fine with short poll intervals and zero busy-wait loops |
| **Neon Postgres Free** | 0.5 GB storage, compute hours cap | Plenty for tens of thousands of watches/runs |

> **Core Economic Insight:** If you rely purely on paid/limited Search APIs at 2-minute intervals, **a single free user wipes out your entire monthly quota in hours.** WatchBell stays free and profitable only because of the **5-Layer Cost Shield** below.

### 3.2 The 5-Layer Cost Shield (Mandatory in v1!)
1. **Tiered Source Strategy (Cheapest First!):**
   - **Layer A — `RSS_FEED` / `DIRECT_URL` ($0 search cost!):** Use `httpx` + `feedparser` / `trafilatura` for exam portals (SSC, UPSC, NTA), blogs, release notes, news RSS feeds, and official government pages! Respect `ETag` / `If-Modified-Since` and `robots.txt`.
   - **Layer B — `WEB_SEARCH` (Paid/Limited):** Reserved ONLY for open-web events with no direct RSS/URL (e.g., breaking news, live match scores).
2. **Shared-Query Result Cache (Cross-User Multiplier!):**
   - Normalize `search_query` + `freshness_window` into a Redis key (`search:cache:{sha256}`).
   - Cache search results for **2–15 minutes** (e.g., `2 min` for `SPORTS`, `15 min` for `NEWS`, `6h` for `EXAMS`).
   - If **100 users** all watch *"Virat Kohli 90 runs"*, you execute **1 search call**, NOT 100! (99% cost savings on viral events!)
3. **Zero-LLM Fingerprint Gate (`$0` when unchanged):**
   - Hash `(canonical_url + normalized_title + snippet)` for every fetched item and compare against `watch_seen_sources`.
   - If zero new/changed items → log `NO_CHANGE` and **skip the LLM entirely** (cuts LLM calls by 70–90%!).
4. **Adaptive Smart Cadence & Mandatory TTL:**
   - Slow watches down automatically when nothing happens or user specifies `daily`.
   - Hard-cap short-interval live watches with mandatory short TTL (`<= 6–8 hours`).
5. **Strict Per-User & Global Circuit Breakers (Practical Free Plan Limits):**

### 3.3 Recommended Practical Per-User Limits
| Limit | `FREE` Plan | `PRO` Plan (Future) | `BYOK` (Power Users — Bring Own Search/LLM Key!) |
|---|---|---|---|
| Active watches | **3–5 total** (max **1** `WEB_SEARCH` live watch `< 15m`) | 25 watches | 50 watches |
| Minimum interval (`RSS_FEED` / `DIRECT_URL`) | **10 min** (6/hr) | 2 min | 2 min |
| Minimum interval (`WEB_SEARCH`) | **15 min** (standard) · **5 min** *(burst, max 4h TTL)* | 2 min | 1 min |
| Daily `WEB_SEARCH` checks per user | **10 / day** *(with global cap!)* | 200 / day | Unlimited (own key) |
| Daily `RSS / URL` checks per user | **48 / day** | 500 / day | 500 / day |
| Daily LLM judge calls per user | **15 / day** | 300 / day | Unlimited (own key) |
| Daily alert emails per user | **10 / day** | 50 / day | 50 / day |
| Manual `Check Now` cooldown | **1 per 5 min** | 1 per 30 sec | 1 per 30 sec |
| Default / Max TTL | `8h` (`< 15m`), `7d` (`15m–1h`), `90d` (`24h`) | Custom up to 180d | Custom up to 365d |
| **Global App Circuit Breaker** | Pause new `WEB_SEARCH` calls at **80% of monthly provider quota** (gracefully notify & fall back to `RSS`/`DIRECT_URL`) | Alert admin to scale plan | Bypassed |

> **Power-user unlock:** Supporting optional **Bring Your Own Key (BYOK)** (user pastes their own Tavily/Brave/Gemini key, encrypted at rest with Fernet/AES-GCM) lets power users watch cricket every 2 minutes for **$0 cost to you**!

### 3.4 Estimated Monthly Cost Scenarios
| Scale | Estimated Infra + API Cost | How It Fits |
|---|---|---|
| **MVP / Demo (1–20 users)** | **$0 / month** | Free tiers across Cloudflare Pages + Render + Neon + Upstash + Resend + Tavily/Brave + Gemini Flash-Lite + RSS/URL scraping |
| **100 Active Free Users** | **~$0–$8 / month** | Mostly RSS/URL + shared cache; optional upgrade to Brave Search paid ($3–$5 per 1,000 queries) or Serper ($50 for 50k credits = $0.001/query!) |
| **1,000 Active Users (5% Pro @ $5/mo = $250 MRR)** | **~$15–$40 / month** | Render Starter ($7/mo no sleep) + Neon + Serper/Brave queries + Gemini Flash-Lite tokens → **>80% gross margin** |

*(Tip: **Serper.dev** and **Brave Search** are vastly cheaper than Tavily at scale; design a clean `SearchProvider` ABC so switching providers takes 1 env var!)*

---

## 4. Python Backend Architecture & Stack

```text
C:\Projects\PythonAIProjects\watchbell-ai\   (https://github.com/UDAY525/watchbell-ai.git)
├── docker-compose.yml              # Postgres 16 (5434 local option), Redis 7, Mailpit (optional)
├── docker-compose.prod.yml         # Self-hosted prod + Caddy
├── render.yaml                     # Render Free Blueprint (PORT=10000 safe)
├── .env.example
├── WATCHBELL_PRD.md
├── backend/
│   ├── Dockerfile                  # python:3.12-slim multi-stage (~150MB, non-root)
│   ├── pyproject.toml              # uv / pip deps + ruff + mypy + pytest
│   ├── alembic.ini
│   ├── alembic/versions/           # V1__init_schema.py (zero create_all!)
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, ProblemDetail handlers, /health
│   │   ├── config.py               # pydantic-settings + fail-fast prod validator
│   │   ├── db.py                   # SQLAlchemy 2.0 async engine (tiny pool for Neon)
│   │   ├── redis_client.py         # redis.asyncio (rediss:// auto-TLS + validation)
│   │   ├── security/               # Argon2/bcrypt, JWT, refresh cookie rotation, rate limit Lua
│   │   ├── auth/                   # register, login, refresh (reuse detection), logout
│   │   ├── watches/                # models, schemas, router, parser, service, quotas
│   │   ├── alerts/                 # inbox, signed email magic-link action handler
│   │   ├── providers/
│   │   │   ├── search/             # base.py, tavily.py, brave.py, serper.py, mock.py
│   │   │   ├── fetchers/           # rss.py (feedparser), webpage.py (httpx + trafilatura)
│   │   │   ├── llm/                # base.py, gemini.py (structured JSON), mock.py
│   │   │   └── notify/             # resend_http.py (HTTPS 443!), webpush.py, telegram.py
│   │   ├── worker/
│   │   │   ├── runner.py           # Poll loop / APScheduler with FOR UPDATE SKIP LOCKED
│   │   │   ├── pipeline.py         # Search -> Cache -> Dedup -> LLM Judge -> Guardrails -> Notify
│   │   │   └── cleanup.py          # TTL expiry, quota reset, expired token purge
│   │   └── events/                 # Single-use 30s Redis SSE tickets + Pub/Sub fan-out
│   └── tests/                      # pytest + Testcontainers / isolated test DB + mocks
└── frontend/                       # React 19 + TS strict + Vite + Tailwind v4 + TanStack Query + Zod
```

### Architecture Flow
```mermaid
flowchart TB
    User["React 19 SPA<br/>(Cloudflare Pages)"]
    API["FastAPI Backend<br/>(Render Free / Fly.io)"]
    Worker["Async Polling Worker<br/>(FOR UPDATE SKIP LOCKED)"]
    Cache["Redis 7 (Upstash)<br/>Shared Search Cache · Quotas · SSE Tickets"]
    Sources["Source Layer<br/>RSS / Direct URL (Free) OR Search API (Cached)"]
    Dedup["SHA-256 Fingerprint Gate<br/>(Skip LLM when unchanged)"]
    LLM["Gemini Flash-Lite Judge<br/>(Strict JSON + URL/Quote Check)"]
    Notify["Resend HTTPS API (443) · Web Push · SSE"]
    PG[("PostgreSQL 16 (Neon)<br/>Alembic Managed")]

    User -->|"REST + Cookie / JWT"| API
    User -.->|"SSE (30s Ticket)"| API
    API --> PG
    API --> Cache
    Worker -->|"Claim due watches"| PG
    Worker --> Cache
    Worker --> Sources
    Sources --> Dedup
    Dedup -->|"New items only"| LLM
    LLM -->|"matched && conf >= 0.80"| Notify
    LLM --> PG
    Notify --> User
```

### Core Python Libraries
- **Web / Validation:** `fastapi`, `uvicorn[standard]`, `pydantic>=2.9`, `pydantic-settings`
- **Database:** `sqlalchemy[asyncio]>=2.0`, `asyncpg`, `alembic`
- **Redis / HTTP:** `redis[hiredis]>=5`, `httpx>=0.27`
- **Auth / Security:** `pwdlib[argon2]` (or `bcrypt`), `pyjwt[crypto]`, `cryptography` (for encrypting optional BYOK keys with Fernet)
- **Scraping / Feeds / AI:** `feedparser`, `trafilatura`, `beautifulsoup4`, `google-genai`
- **Notifications:** `pywebpush` (VAPID Web Push), raw `httpx` to `https://api.resend.com/emails` (NOT SMTP!)
- **Testing & Quality:** `pytest`, `pytest-asyncio`, `respx` (mock httpx), `ruff`, `mypy --strict`

---

## 5. Complete PostgreSQL Schema (Alembic `0001_init_schema`)

```sql
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Users & Daily Quotas
CREATE TABLE users (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email                   VARCHAR(255) NOT NULL,
    password_hash           VARCHAR(255) NOT NULL,
    display_name            VARCHAR(100) NOT NULL,
    timezone                VARCHAR(64)  NOT NULL DEFAULT 'UTC',
    plan_tier               VARCHAR(20)  NOT NULL DEFAULT 'FREE', -- FREE, PRO
    daily_search_used       INT          NOT NULL DEFAULT 0,
    daily_search_limit      INT          NOT NULL DEFAULT 10,
    daily_direct_used       INT          NOT NULL DEFAULT 0,
    daily_direct_limit      INT          NOT NULL DEFAULT 48,
    daily_llm_used          INT          NOT NULL DEFAULT 0,
    daily_llm_limit         INT          NOT NULL DEFAULT 15,
    daily_email_used        INT          NOT NULL DEFAULT 0,
    daily_email_limit       INT          NOT NULL DEFAULT 10,
    quota_reset_date        DATE         NOT NULL DEFAULT CURRENT_DATE,
    byok_search_key_enc     TEXT,                                 -- Optional Fernet-encrypted key
    byok_llm_key_enc        TEXT,
    telegram_chat_id        VARCHAR(64),
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_plan_tier CHECK (plan_tier IN ('FREE', 'PRO'))
);
CREATE UNIQUE INDEX uq_users_email_lower ON users (LOWER(email));

-- 2. Refresh Tokens (Rotation + Family Reuse Detection)
CREATE TABLE refresh_tokens (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_id               UUID         NOT NULL,
    token_hash              VARCHAR(64)  NOT NULL UNIQUE,
    expires_at              TIMESTAMPTZ  NOT NULL,
    used_at                 TIMESTAMPTZ,
    revoked_at              TIMESTAMPTZ,
    user_agent              VARCHAR(255),
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_refresh_family ON refresh_tokens (family_id);

-- 3. Watches (Scheduled Event Monitors)
CREATE TABLE watches (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title                   VARCHAR(160) NOT NULL,
    user_prompt             TEXT         NOT NULL,
    source_type             VARCHAR(20)  NOT NULL DEFAULT 'WEB_SEARCH', -- WEB_SEARCH, RSS_FEED, DIRECT_URL
    search_query            VARCHAR(300),
    target_url              TEXT,
    condition_text          TEXT         NOT NULL,
    category                VARCHAR(32)  NOT NULL DEFAULT 'GENERAL', -- SPORTS, EXAMS, NEWS, MEETINGS, PRICE, GENERAL
    status                  VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE, PAUSED, TRIGGERED, EXPIRED, ARCHIVED, ERROR
    mode                    VARCHAR(20)  NOT NULL DEFAULT 'ONE_SHOT', -- ONE_SHOT, RECURRING
    check_interval_sec      INT          NOT NULL,
    freshness_window_hrs    INT          NOT NULL DEFAULT 24,
    confidence_threshold    NUMERIC(3,2) NOT NULL DEFAULT 0.80,
    cooldown_sec            INT          NOT NULL DEFAULT 3600,
    notify_email            BOOLEAN      NOT NULL DEFAULT TRUE,
    notify_push             BOOLEAN      NOT NULL DEFAULT TRUE,
    notify_in_app           BOOLEAN      NOT NULL DEFAULT TRUE,
    notify_telegram         BOOLEAN      NOT NULL DEFAULT FALSE,
    last_etag               VARCHAR(255),
    last_modified_hdr       VARCHAR(255),
    checks_run              INT          NOT NULL DEFAULT 0,
    consecutive_errors      INT          NOT NULL DEFAULT 0,
    next_check_at           TIMESTAMPTZ  NOT NULL,
    last_checked_at         TIMESTAMPTZ,
    last_triggered_at       TIMESTAMPTZ,
    cooldown_until          TIMESTAMPTZ,
    expires_at              TIMESTAMPTZ  NOT NULL,
    locked_until            TIMESTAMPTZ, -- Lease lock for FOR UPDATE SKIP LOCKED safety
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_source_type CHECK (source_type IN ('WEB_SEARCH','RSS_FEED','DIRECT_URL')),
    CONSTRAINT chk_status      CHECK (status IN ('ACTIVE','PAUSED','TRIGGERED','EXPIRED','ARCHIVED','ERROR')),
    CONSTRAINT chk_mode        CHECK (mode IN ('ONE_SHOT','RECURRING')),
    CONSTRAINT chk_interval    CHECK (check_interval_sec BETWEEN 60 AND 604800),
    CONSTRAINT chk_conf        CHECK (confidence_threshold BETWEEN 0.50 AND 0.99)
);
CREATE INDEX idx_watches_due ON watches (next_check_at) WHERE status = 'ACTIVE';
CREATE INDEX idx_watches_user ON watches (user_id, created_at DESC);

-- 4. Seen Source Fingerprints (Zero-LLM Dedup Gate)
CREATE TABLE watch_seen_sources (
    watch_id                UUID         NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    content_hash            VARCHAR(64)  NOT NULL,
    source_url              TEXT         NOT NULL,
    first_seen_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (watch_id, content_hash)
);

-- 5. Check Audit Log (Transparent Per-Watch Timeline)
CREATE TABLE watch_check_runs (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    watch_id                UUID         NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    outcome                 VARCHAR(24)  NOT NULL, -- NO_RESULTS, NO_CHANGE, NO_MATCH, MATCHED, CACHE_HIT, ERROR, QUOTA_SKIPPED
    sources_fetched         INT          NOT NULL DEFAULT 0,
    new_sources_count       INT          NOT NULL DEFAULT 0,
    cache_hit               BOOLEAN      NOT NULL DEFAULT FALSE,
    llm_invoked             BOOLEAN      NOT NULL DEFAULT FALSE,
    confidence              NUMERIC(3,2),
    note                    TEXT,
    duration_ms             INT          NOT NULL DEFAULT 0,
    checked_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_runs_watch ON watch_check_runs (watch_id, checked_at DESC);

-- 6. Triggered Alerts (Evidence + Signed One-Click Action Link)
CREATE TABLE watch_alerts (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    watch_id                UUID         NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
    user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    headline                VARCHAR(240) NOT NULL,
    summary                 TEXT         NOT NULL,
    evidence_quote          TEXT         NOT NULL,
    source_url              TEXT         NOT NULL,
    confidence              NUMERIC(3,2) NOT NULL,
    watch_closed            BOOLEAN      NOT NULL DEFAULT TRUE,
    action_token_hash       VARCHAR(64)  UNIQUE,
    action_expires_at       TIMESTAMPTZ,
    user_action             VARCHAR(20), -- KEEP_WATCHING, DISMISSED
    acknowledged_at         TIMESTAMPTZ,
    triggered_at            TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_alerts_user ON watch_alerts (user_id, triggered_at DESC);

-- 7. Web Push Subscriptions (VAPID)
CREATE TABLE push_subscriptions (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint                TEXT         NOT NULL UNIQUE,
    p256dh_key              TEXT         NOT NULL,
    auth_key                TEXT         NOT NULL,
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 8. Global Monthly Provider Usage Counter (Circuit Breaker)
CREATE TABLE provider_usage_monthly (
    month_key               VARCHAR(7)   NOT NULL, -- e.g. '2026-12'
    provider_name           VARCHAR(32)  NOT NULL, -- tavily, brave, serper, gemini, resend
    request_count           INT          NOT NULL DEFAULT 0,
    monthly_limit           INT          NOT NULL,
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (month_key, provider_name)
);
```

---

## 6. Verification Pipeline (Anti-Hallucination + Low Cost)

1. **Pre-flight Check:** Verify `status == 'ACTIVE'`, `now < expires_at`, `cooldown_until` passed, user quota available, global provider circuit breaker `< 80%` (or user has BYOK key).
2. **Fetch Content:**
   - `RSS_FEED` / `DIRECT_URL`: Send conditional HTTP (`If-None-Match` / `If-Modified-Since`). On `304 Not Modified` → log `NO_CHANGE` (`$0`!). Guard against SSRF (block private IPs `127.0.0.0/8`, `10.0.0.0/8`, `169.254.169.254`, `localhost`, `::1`!).
   - `WEB_SEARCH`: Check Redis shared cache (`search:cache:{sha256}`). On miss, query provider with freshness filter (`past_hour` / `past_day` / `past_week`) and cache result.
3. **Fingerprint Dedup Gate:** Compute `sha256(canonical_url + "|" + normalized_title + "|" + snippet)`. Filter to items NOT in `watch_seen_sources`. If empty → log `NO_CHANGE`, skip LLM!
4. **LLM Strict Judge (Only on new items):** Send current UTC + user local date, watch `condition_text`, and new snippets only. Require strict Pydantic-validated JSON:
   ```json
   {
     "matched": true,
     "confidence": 0.93,
     "headline": "Virat Kohli reaches 88* against Australia",
     "summary": "Kohli moved to 88 not out in the 34th over.",
     "evidence_quote": "Virat Kohli 88* (91b) moves India past 210...",
     "source_url": "https://...",
     "is_stale_or_old_event": false
   }
   ```
5. **Hard Server-Side Post-Guards (Never Trust LLM Output Blindly):**
   - Reject if `confidence < watch.confidence_threshold`.
   - Reject if `is_stale_or_old_event == True`.
   - Reject if `source_url` does **not** literally exist in the fetched results list!
   - Reject if `evidence_quote` has insufficient substring/token overlap with the matched snippet!
6. **Commit & Post-Commit Notify:**
   - Save seen fingerprints, `watch_check_runs`, and `watch_alerts`.
   - If `ONE_SHOT` → set `status = 'TRIGGERED'`. If `RECURRING` → set `cooldown_until = now + cooldown_sec`.
   - **ONLY AFTER DB COMMIT** → publish SSE event to Redis Pub/Sub, send Resend HTTPS email (with single-use **"Keep Watching"** link), and send Web Push!

---

## 7. API Endpoints (`/api/v1`)

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health` | Public | Fast liveness check (`{"status":"ok"}`) — **NO external SMTP/LLM/Search calls!** |
| `POST` | `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` | Public/Cookie | JWT in JSON + HttpOnly refresh cookie rotation & family reuse revocation |
| `GET` | `/users/me` | Bearer | Profile + daily quota counters |
| `PATCH` | `/users/me/preferences` | Bearer | Timezone, optional encrypted BYOK keys, Telegram chat ID |
| `POST` | `/watches/parse` | Bearer | Natural-language prompt → structured editable preview + estimated daily cost |
| `POST` | `/watches` | Bearer | Create watch (validates tier caps, min interval, max TTL, SSRF on URL) |
| `GET` | `/watches?status=` | Bearer | List watches with `server_now` & `next_check_at` |
| `GET` | `/watches/{id}` | Bearer | Watch details + paginated `watch_check_runs` audit timeline |
| `PATCH` | `/watches/{id}` | Bearer | Update interval, mode, channels, pause/resume |
| `POST` | `/watches/{id}/check-now` | Bearer | Manual check (5-min cooldown on FREE) |
| `POST` | `/watches/{id}/keep-watching` | Bearer | Re-arm triggered watch as `RECURRING` (preserves seen hashes) |
| `DELETE` | `/watches/{id}` | Bearer | Delete watch |
| `GET` | `/alerts` | Bearer | Triggered alerts inbox with evidence & source links |
| `GET` | `/alerts/action/{token}?action=keep\|dismiss` | Signed Token | 1-click email button (no login needed, single-use hashed token) |
| `POST` | `/push/subscribe` | Bearer | Register VAPID Web Push subscription |
| `POST` | `/events/ticket` | Bearer | Mint 30s single-use SSE ticket in Redis |
| `GET` | `/events/stream?ticket=` | Ticket | Real-time SSE (`Accept: text/event-stream` returns `401` JSON on bad ticket!) |

---

## 8. Exhaustive Edge-Case Matrix (All Must Have Automated Tests)

| # | Edge Case | Required Safeguard |
|---|---|---|
| **1** | **Old article from last year triggers false alert** (e.g., 2023 Kohli score in 2026) | Inject current UTC + user local date into search filter and LLM prompt; reject `is_stale_or_old_event=True`. |
| **2** | **LLM hallucinates match / fake URL / invented quote** | Reject unless `source_url` exists verbatim in fetched results AND `evidence_quote` overlaps fetched snippet text. |
| **3** | **Forgotten live-match watch burns quota overnight** | Mandatory `expires_at` TTL (`<= 8h` for burst intervals); cleanup job marks `EXPIRED`. |
| **4** | **Unchanged results waste LLM tokens** | SHA-256 fingerprint gate (`watch_seen_sources`) skips LLM on unchanged content; HTTP `304` skips parsing on RSS/URL. |
| **5** | **100 users watching same viral event** | Shared Redis search cache (`search:cache:{sha256}`) serves 99 of them from cache (1 API call total). |
| **6** | **Duplicate alert spam in `RECURRING` mode** | Seen fingerprints persist + `cooldown_until` enforced. |
| **7** | **SSRF attack via `DIRECT_URL` or `RSS_FEED`** | Resolve DNS & block private/loopback/link-local/metadata IPs (`127.*`, `10.*`, `169.254.169.254`, `::1`, `localhost`) + restrict schemes to `http`/`https` + max response size 2 MB + redirect re-check. |
| **8** | **Search/LLM API `429` or outage** | Exponential backoff (`interval * 2^n`, capped at `6h`); after 5 consecutive failures mark `ERROR` and notify user gently. |
| **9** | **Multi-instance duplicate polling** | Atomic claim query using `FOR UPDATE SKIP LOCKED` + `locked_until` lease. |
| **10** | **Ambiguous prompt (*"notify me when match happens"*)** | `/watches/parse` returns `needs_clarification=True` + follow-up suggestions instead of creating a bad watch. |
| **11** | **Runaway monthly search bill** | `provider_usage_monthly` global circuit breaker halts new `WEB_SEARCH` calls at 80% quota (keeps `RSS`/`DIRECT_URL` + BYOK working!). |
| **12** | **Refresh token replay attack** | Family-scoped revocation commits even when raising HTTP `401`. |
| **13** | **Prompt injection inside scraped web page** | Wrap untrusted web snippets inside explicit delimiters in LLM prompt, instruct judge to ignore instructions inside content, enforce strict Pydantic JSON + URL/quote post-checks. |
| **14** | **Broken `Keep Watching` link clicked twice or expired** | Single-use hashed token with expiry (`action_expires_at`); second click shows friendly *"Already updated"* page instead of 500 error. |
| **15** | **Cross-user IDOR** | Every watch/alert query filters strictly by authenticated `user_id` from JWT — never trust client `user_id`. |

---

## 9. Hard-Earned Lessons From Our Cadence Deployment (DO NOT REPEAT!)

Every item below actually broke during our Cadence build/deploy. Bake the fix in from commit 1:

1. **Render Free blocks outbound SMTP (`25`, `465`, `587`)!**  
   - *What broke:* `smtp.resend.com:587` hung for 134 seconds → Actuator `MailHealthIndicator` failed `/actuator/health` → Render returned `502` and killed our otherwise healthy container in a restart loop!  
   - *Fix:* Send ALL Resend emails via **Resend HTTPS REST API (`POST https://api.resend.com/emails` on port `443`)**, never `smtplib`!
2. **`/health` must NEVER dial external services** (SMTP, Redis, Search API, LLM). Keep `/health` a fast `{"status":"ok"}` (or optional `/ready` checking only Postgres with a 2s timeout).
3. **Render injects `PORT` (default `10000`), not `SERVER_PORT`.**  
   - *Fix:* Always launch Uvicorn with `exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
4. **Upstash Redis URL copy-paste trap:**  
   - Users often copy the REST URL (`https://...`) or duplicate `.upstash.io`. Validate `REDIS_URL` starts with `redis://` or `rediss://` on startup with a clear error message, and let the Redis client auto-enable TLS for `rediss://`.
5. **Neon PostgreSQL pooler + migration driver gotchas:**  
   - Drop `&channel_binding=require` if the driver complains; keep `?sslmode=require`.
   - Use **direct** (non-`-pooler`) endpoint for Alembic migrations when possible (PgBouncer transaction poolers break session-level advisory locks!).
   - Keep app DB pool tiny (`pool_size=3, max_overflow=2`) so serverless free-tier Postgres never runs out of connections.
6. **Cross-origin cookie trap (`*.pages.dev` ↔ `*.onrender.com`):**  
   - Split-origin free tiers are **cross-site**, so cookies MUST be `SameSite=None; Secure=True; HttpOnly=True`, AND CORS must set `allow_credentials=True` with exact trimmed origin (no trailing slash, never `*`!).
   - If using a custom domain (`app.domain.com` + `api.domain.com`), switch to `SameSite=Lax`.
7. **Render Free sleeps after 15 min idle:**  
   - Pair with a free **https://cron-job.org** ping to `/health` every **12 minutes** (1 service stays inside Render's 750 free hours/month!).
   - On wake-up, the polling worker immediately catches up on any overdue `next_check_at <= NOW()` watches.
8. **Docker build speed & RAM tuning:**  
   - Don't run redundant offline/pre-download steps when Render Free lacks layer caching — install deps cleanly once in a multi-stage `python:3.12-slim` image as a non-root user.
   - Python FastAPI fits effortlessly in 512 MB RAM (~80–130 MB RSS) — **much** faster and lighter than JVM on 0.1 CPU!
9. **Local Windows PostgreSQL port `5432` collision:**  
   - A native Windows Postgres service bound to `0.0.0.0:5432` can silently hijack Docker's `cadence-postgres` mapping and cause `FATAL: password authentication failed`. Default local `.env` instructions to mention `POSTGRES_PORT=5434` if `5432` is taken!
10. **Test suite DB isolation & Docker Engine 29+ (`API 1.55`):**  
    - **Never** let tests connect to and `TRUNCATE` the local dev database! Use Testcontainers (with up-to-date `testcontainers` supporting Docker API `>= 1.44`) or a dedicated `watchbell_test` DB.
11. **Zero-leak SSE + `Accept: text/event-stream`:**  
    - Never pass JWT in `?token=`. Mint a 30s single-use Redis `GETDEL` ticket.
    - When rejecting an invalid ticket on `/events/stream`, return `401` JSON directly (avoid `406 Not Acceptable` content-negotiation errors when browser `EventSource` sends `Accept: text/event-stream`).
    - Publish Redis/SSE events **ONLY after the DB transaction commits**!
12. **Fail fast on placeholder `JWT_SECRET` in `prod`:**  
    - Validate at startup that `JWT_SECRET` is set, `>= 32 bytes`, and doesn't match the dev example.
13. **Frontend production essentials from day 1:**  
    - Use `VITE_API_BASE_URL` (empty string for Vite/Nginx same-origin proxy, Render URL for Cloudflare Pages).
    - Add React `ErrorBoundary`, Vite `manualChunks`, `public/_redirects` (`/* /index.html 200`), `public/favicon.svg`, and `pnpm-workspace.yaml` with `onlyBuiltDependencies: [esbuild]` (fixes pnpm 11 strict build-script warning).
    - Always verify CORS preflight (`OPTIONS`) with live `Origin` before declaring deploy done.
14. **Free-tier host traps to avoid:**  
    - **Oracle Cloud Always Free** often rejects debit cards — only pick it if you have a credit card.
    - **Hugging Face Spaces Docker** blocks outbound ports `5432`, `6379`, and `587` — cannot connect to Neon or Upstash!
    - **Fly.io** only gives $5/mo free credit *after* card verification (otherwise 7-day $1 trial).
    - **Render Free + Cloudflare Pages + Neon + Upstash + Resend HTTPS API + cron-job.org** works reliably with **zero credit card**.
15. **Ignore `.wrangler/`, `.env`, `.env.prod`, `.env.cloud`** in `.gitignore` before the first commit, and commit your local `.env.example` cleanly.

---

## 10. Phased Build Plan

### Phase 1 — Python Backend & Verification
1. Scaffold `docker-compose.yml`, `.env.example`, `backend/pyproject.toml`, `backend/Dockerfile`, `render.yaml`, and Alembic migration `0001_init_schema`.
2. Implement `config.py` (with prod `JWT_SECRET` + `REDIS_URL` validators), `/health`, RFC 7807 error handlers, Auth (JWT + HttpOnly refresh rotation + family reuse revocation), and Redis Lua rate limiter.
3. Implement `SearchProvider` (`tavily`, `brave`, `serper`, `mock`), `RssFetcher`/`WebpageFetcher` (with SSRF protection & `ETag`/`304`), `LlmJudge` (`gemini`, `mock`), and `ResendHttpNotifier` (`httpx` over port `443`).
4. Implement `/watches/parse`, CRUD, quota checks, shared Redis search cache, fingerprint dedup gate, URL/quote anti-hallucination post-guards, `FOR UPDATE SKIP LOCKED` worker loop, `Keep Watching` magic-link action endpoint, and SSE ticket broker.
5. **Verification Gate:** `pytest` covering all 15 edge cases in Section 8, plus verified OpenAPI at `/docs`.

### Phase 2 — React Frontend & Web Push
1. Scaffold React 19 + TS strict + Vite + Tailwind v4 + TanStack Query + Zod + Framer Motion.
2. Build Auth flow (in-memory JWT + silent refresh), Landing Page with clickable example watch chips, **One-Sentence Watch Creator** with live quota cost preview, Active Watches board, Alerts Inbox (evidence quote + source link + **Keep Watching** / **Archive**), Per-Watch Audit Timeline, Quota meter, and Web Push subscription toggle.
3. Deploy frontend to **Cloudflare Pages** + backend to **Render Free** + **cron-job.org** keep-alive ping.

### Phase 3 — Growth & Power Features
1. **Telegram Bot** delivery (huge for live cricket scores & exam notifications in India!).
2. **Watch Templates Gallery** (1-click Cricket Milestone, Exam Notification, Meeting Outcome, Price/Release Drop).
3. **BYOK Settings** (Fernet-encrypted user API keys for unlimited personal polling).
4. Optional webhook integration into **Cadence** standups.
