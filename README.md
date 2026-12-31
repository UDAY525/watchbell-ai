# WatchBell — Natural-Language Web Event Watcher

> *"Set it once. Know the moment it happens."*

WatchBell monitors real-world events (live cricket scores, exam notifications, meeting outcomes, product launches) from a single sentence, verifies matches against live sources with strict anti-hallucination post-guards, and alerts you with cited proof across In-App SSE, Resend HTTPS Email, Web Push, and Telegram.

## Architecture

- **Backend (`backend/`)**: Python 3.11/3.12 · FastAPI · SQLAlchemy 2.0 (Async) · Alembic · PostgreSQL 16 (Neon) · Redis 7 (Upstash) · Async polling worker (`FOR UPDATE SKIP LOCKED`)
- **Frontend (`frontend/`)**: React 19 · TypeScript (`strict` + `exactOptionalPropertyTypes`) · Vite · Tailwind CSS v4 · TanStack Query · Zod · Framer Motion · pnpm 11

### 5-Layer Cost Shield
1. **Cheapest source first**: `RSS_FEED` / `DIRECT_URL` (`$0` search cost) with conditional HTTP (`ETag` / `304 Not Modified`), reserving `WEB_SEARCH` for open-web events.
2. **Shared Redis search cache**: Normalized `search:cache:{sha256}` shares results across users watching viral events.
3. **Zero-LLM fingerprint gate**: SHA-256 `(canonical_url | title | snippet)` stored in `watch_seen_sources` skips the LLM completely when unchanged.
4. **Mandatory TTL & smart cadence**: Short-interval burst watches auto-expire (`<= 4h` for free `WEB_SEARCH` burst, `<= 8h` otherwise).
5. **Per-user quotas & global circuit breaker**: `provider_usage_monthly` pauses non-BYOK `WEB_SEARCH` calls at 80% monthly limit while keeping `RSS`/`DIRECT_URL` and BYOK keys running.

## Quickstart (Local Dev)

### 1. Environment
```powershell
Copy-Item .env.example .env
```
> **Windows PostgreSQL note:** `docker-compose.yml` maps PostgreSQL to port `5434` by default to avoid colliding with a native Windows PostgreSQL service on `5432`.

### 2. Start PostgreSQL + Redis
```powershell
docker compose up -d postgres redis
```

### 3. Run Alembic Migrations & Backend API
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```
- Liveness check: `http://localhost:8000/health` (`{"status":"ok"}`)
- Readiness check (Postgres only, 2s timeout): `http://localhost:8000/ready`
- OpenAPI docs: `http://localhost:8000/docs`

### 4. Run Backend Tests (All 15 PRD Edge Cases)
Tests use an isolated temporary DB by default (or `TEST_DATABASE_URL` pointing to a dedicated `watchbell_test` Postgres DB) and **never** touch your dev DB.
```powershell
cd backend
.\.venv\Scripts\pytest -v
```

### 5. Run Frontend
```powershell
cd frontend
pnpm install
pnpm dev
```
Open `http://localhost:5173`. Vite proxies `/api` and `/health` to `http://127.0.0.1:8000`.

## Free-Tier Production Deployment Checklist

- **Frontend (Cloudflare Pages)**:
  - Build command: `pnpm build`
  - Output dir: `dist`
  - Env var: `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`
  - `public/_redirects` handles SPA routing.
- **Backend (Render Free)**:
  - Deploy using `render.yaml` (`PORT=10000`, `healthCheckPath: /health`).
  - Set `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`, and exact trimmed `CORS_ORIGINS=https://<your-app>.pages.dev` (no trailing slash, never `*`).
  - Generate `JWT_SECRET` (`>= 32` random bytes) and `FERNET_KEY`.
  - Use **Upstash** `rediss://...` URL (NOT the `https://` REST URL).
  - Run `alembic upgrade head` against your **Neon direct** (non-`-pooler`) endpoint.
  - Set **Resend** via HTTPS REST API (`EMAIL_PROVIDER=resend`, `RESEND_API_KEY=...`) — never SMTP!
- **Keep-Alive**:
  - Schedule a free [cron-job.org](https://cron-job.org) GET request to `https://<your-render-service>.onrender.com/health` every **12 minutes**.
