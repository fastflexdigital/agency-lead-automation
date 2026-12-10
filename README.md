# FastFlex LeadFlow

**Capture every lead. Automate every follow-up. Convert opportunities into clients.**

FastFlex LeadFlow is a portfolio project exploring how small marketing and digital agencies can centralize incoming enquiries and manage their lead follow-up process.

> **Status:** Deployed live on Render (free tier). Public capture, authentication, the React dashboard, notification/follow-up automation (M1–M5), AI-assisted lead features (M6), and the public demo (M7) are complete.

## Live Demo

- **Web app:** https://fastflex-leadflow-web-xzxq.onrender.com
- **API:** https://fastflex-leadflow-api-xzxq.onrender.com (interactive docs at [/docs](https://fastflex-leadflow-api-xzxq.onrender.com/docs))
- **Repository:** https://github.com/fastflexdigital/agency-lead-automation
- **Walkthrough:** [docs/demo.md](docs/demo.md)

The demo runs on Render's free tier. Free web services sleep after 15 minutes of inactivity and take about a minute to wake up. The free PostgreSQL instance expires 30 days after creation (with a 14-day upgrade grace period). Seeded admin credentials are supplied through the `SEED_ADMIN_*` environment variables and are not committed to the repository.

## Screenshots

| Login | Dashboard |
|---|---|
| ![Login](docs/screenshots/01-login.png) | ![Dashboard](docs/screenshots/02-dashboard.png) |

| Leads | Lead details with AI suggestion and reply |
|---|---|
| ![Leads](docs/screenshots/03-leads.png) | ![Lead details](docs/screenshots/05-lead-details-ai.png) |

## The Problem

Small agencies may receive enquiries through website forms, landing pages, advertising campaigns, and manual channels. Managing these enquiries across separate tools can make it difficult to track conversations and follow up consistently.

## Proposed Solution

LeadFlow aims to provide a central application for capturing, organizing, and tracking incoming leads.

## Planned Features

- Public lead submission form
- Input validation and normalization
- Duplicate lead detection
- Lead status and activity management
- Staff authentication
- Agency dashboard and lead statistics
- Automated notifications and follow-up workflows
- Optional AI-assisted lead categorization, summaries and suggested replies

## Proposed Technology Stack

| Component | Technology |
|---|---|
| Frontend | React + Vite |
| Backend | Python + FastAPI |
| Database | PostgreSQL |
| Validation | Pydantic |
| Automation | n8n |
| AI integration | Gemini API (optional phase) |
| Testing | pytest, Vitest + Testing Library |
| Version control | Git + GitHub |

## Architecture

```text
Website / Lead Form
        |
        v
   React Frontend
        |
        v
    FastAPI API
        |
        v
    PostgreSQL
        |
        v
  Automation Events
        |
        v
       n8n
        |
        v
Notifications / Follow-ups
```

FastAPI will remain the source of truth for lead records. Automation workflows will handle external actions such as notifications and reminders.

## Development Roadmap

| Milestone | Scope | Status |
|---|---|---|
| M1 | Backend foundation and configuration | Complete |
| M2 | Public lead capture and validation | Complete |
| M3 | Authentication and lead management | Complete |
| M4 | Agency dashboard | Complete |
| M5 | Notifications and follow-up automation | Complete |
| M6 | AI-assisted lead features | Complete |
| M7 | Deployment, testing and documentation | In progress |

See the repository's GitHub Milestones and Issues for implementation tasks.

## Running Locally

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
alembic upgrade head
python create_admin.py --email admin@example.com --password "ChangeMe123!" --name "Admin" --role Admin
uvicorn app.main:app --reload
```

API docs are served at http://127.0.0.1:8000/docs.

### Frontend

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

The dashboard runs at http://localhost:5173. The backend allows this origin via `CORS_ORIGINS`. Run frontend tests with `npm test`.

### Docker Compose

The full stack can run with PostgreSQL, the FastAPI backend, and an nginx-served frontend:

```powershell
Copy-Item .env.example .env
# Edit .env and replace POSTGRES_PASSWORD and JWT_SECRET_KEY.
docker compose up --build -d
docker compose exec backend python create_admin.py --email admin@example.com --password "ChangeMe123!" --name "Admin" --role Admin
```

Open http://localhost:8080. The backend applies migrations on startup, exposes `/api/health` for liveness and `/api/ready` for readiness, and the frontend proxies API and docs requests through nginx. See [docs/deployment.md](docs/deployment.md) for production configuration, health checks, migrations, and hosting notes.

## Testing and CI

```powershell
cd backend
.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing --cov-fail-under=85

cd ..\frontend
npm run test:coverage
npm run build
```

The backend suite must stay at or above 85% coverage. Frontend coverage thresholds are 80% statements/lines/functions and 65% branches. GitHub Actions runs migrations, backend and frontend tests, the frontend build, and Docker image builds. Current backend result: **149 tests passing at 88.46% coverage**.

## Frontend Decisions

- **Token storage:** the JWT is stored in `localStorage` so staff stay signed in across browser restarts. This is a deliberate MVP trade-off; a hardening pass (M7) can move to httpOnly cookies.
- **Language:** the frontend uses JavaScript (JSX) rather than TypeScript to keep M4 focused. A TypeScript migration can be evaluated during M7.

## n8n Notifications and Follow-ups (M5)

FastAPI remains the source of truth. Outbound events are written to a transactional outbox in the same database transaction as the lead or follow-up change, then delivered by an in-process dispatcher. This means a committed lead always has a persisted `lead.created` delivery, even if n8n is temporarily unavailable.

### Configuration

```text
N8N_WEBHOOK_URL=https://your-n8n-instance/webhook/lead-events
N8N_WEBHOOK_TIMEOUT_SECONDS=10
PUBLIC_BASE_URL=http://127.0.0.1:8000
N8N_CALLBACK_SECRET=replace-with-a-long-random-secret
N8N_CALLBACK_TOLERANCE_SECONDS=300
N8N_CALLBACK_MAX_BODY_BYTES=65536

DISPATCH_ENABLED=true
DISPATCH_INTERVAL_SECONDS=30
DISPATCH_BATCH_SIZE=20
AUTO_FOLLOW_UP_DELAY_HOURS=0

FOLLOW_UP_MAX_ATTEMPTS=3
FOLLOW_UP_MAX_DELIVERY_GENERATIONS=3
FOLLOW_UP_RETRY_BASE_SECONDS=60
FOLLOW_UP_RETRY_MAX_SECONDS=3600
FOLLOW_UP_PROCESSING_TIMEOUT_MINUTES=30

DELIVERY_MAX_ATTEMPTS=3
DELIVERY_RETRY_BASE_SECONDS=60
DELIVERY_RETRY_MAX_SECONDS=3600
DELIVERY_PROCESSING_TIMEOUT_SECONDS=300
```

`N8N_WEBHOOK_URL` and `N8N_CALLBACK_SECRET` are secrets. Keep them in `.env`, never in source control. If the webhook URL is empty, outbox rows stay `Pending`; the dispatcher does not discard them. If the callback secret is empty, the callback endpoint returns `503`.

Automatic follow-up creation is disabled by default (`AUTO_FOLLOW_UP_DELAY_HOURS=0`). Set a positive number of hours to create one follow-up when a lead is captured.

### Outbound events

All events use one webhook URL and are routed by the `event` field.

`lead.created`:

```json
{
  "event": "lead.created",
  "event_id": "lead:42:created",
  "lead_id": 42,
  "name": "Jane Doe",
  "email": "jane@example.com",
  "phone": "+12025550123",
  "company": "Acme Agency",
  "source": "website",
  "created_at": "2026-12-06T12:30:00+00:00"
}
```

`follow_up.due`:

```json
{
  "event": "follow_up.due",
  "event_id": "follow_up:7:due:1",
  "follow_up_id": 7,
  "lead_id": 42,
  "name": "Jane Doe",
  "email": "jane@example.com",
  "phone": "+12025550123",
  "due_at": "2026-12-08T09:00:00+00:00",
  "attempt": 1,
  "notes": "Check budget and timeline",
  "callback_url": "http://127.0.0.1:8000/api/webhooks/n8n/follow-ups/7/events"
}
```

### Callbacks

After n8n handles a `follow_up.due` event, it calls `callback_url` with:

```json
{
  "event_id": "n8n-run-abc123",
  "event_type": "follow_up.completed",
  "status": "Completed",
  "completed_at": "2026-12-08T09:05:00+00:00"
}
```

For failures, use `event_type: "follow_up.failed"`, `status: "Failed"`, and an optional `error` string. The timestamp and signature headers are required:

```text
X-LeadFlow-Timestamp: 1765184700
X-LeadFlow-Signature: sha256=<hex digest>
```

The signature is HMAC-SHA256 over `<timestamp>.<raw request body>`. Callbacks are rejected when the timestamp is outside the tolerance window, the signature is invalid, the event type and status disagree, or the body exceeds the configured limit. Callback event IDs are unique and replayed IDs return a `duplicate` response. Applying a callback and recording the inbound event happen in one transaction.

### Delivery behavior

- Each delivery has its own attempt counter and immutable attempt history. HTTP retry failures only change the delivery.
- A follow-up execution attempt is consumed only after n8n accepts the event with a 2xx response.
- Delivery generations use stable unique event IDs (`follow_up:{id}:due:{generation}`). Delivery retries do not consume execution attempts.
- Failed deliveries are retried with exponential backoff up to `DELIVERY_MAX_ATTEMPTS`.
- If delivery retries are exhausted, the follow-up returns to `Pending` for a new delivery generation while `FOLLOW_UP_MAX_DELIVERY_GENERATIONS` allows it. After that it becomes `Failed` with `failure_reason=delivery_exhausted`, without consuming an execution attempt.
- A successful `follow_up.due` delivery leaves the follow-up in `Processing` until n8n calls back.
- Stale `Processing` follow-ups become `Failed` with `failure_reason=processing_timeout`; they do not auto-restart.
- Staff can inspect deliveries, retry a failed follow-up, cancel a pending/failed follow-up, or mark one complete. Staff retry extends both execution and delivery-generation allowances without deleting the audit history.
- Stored payloads and secrets are never written to logs.

### Follow-up API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/leads/{lead_id}/follow-ups` | Create a follow-up; optional `Idempotency-Key` |
| `GET` | `/api/leads/{lead_id}/follow-ups` | List a lead's follow-ups |
| `GET` | `/api/follow-ups` | List/filter follow-ups |
| `GET` | `/api/follow-ups/{id}` | Read one follow-up |
| `GET` | `/api/follow-ups/{id}/deliveries` | Read delivery attempts |
| `PATCH` | `/api/follow-ups/{id}` | Edit a pending/failed follow-up |
| `POST` | `/api/follow-ups/{id}/cancel` | Cancel a pending/failed follow-up |
| `POST` | `/api/follow-ups/{id}/retry` | Retry a failed follow-up |
| `POST` | `/api/follow-ups/{id}/complete` | Mark a follow-up complete |

All follow-up endpoints except the signed n8n callback require staff authentication.

## AI-Assisted Lead Categorization (M6)

AI categorization is optional and disabled by default. It supports two interchangeable providers selected with `AI_PROVIDER`: Google Gemini (`gemini`) and any OpenAI-compatible chat-completions API such as NVIDIA NIM (`openai`). It is triggered explicitly by staff from the lead detail page; creating or opening a lead never calls the provider automatically. Suggestions are stored separately from canonical lead data and never overwrite lead fields.

### Configuration

```text
AI_ENABLED=false
AI_PROVIDER=gemini

# AI_PROVIDER=gemini
GEMINI_ENABLED=false
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta
GEMINI_TIMEOUT_SECONDS=15
GEMINI_MAX_OUTPUT_TOKENS=256
GEMINI_GENERATION_LOCK_SECONDS=30

# AI_PROVIDER=openai (OpenAI-compatible, e.g. NVIDIA NIM)
OPENAI_API_KEY=
OPENAI_MODEL=minimaxai/minimax-m3.1-flash
OPENAI_API_BASE_URL=https://integrate.api.nvidia.com/v1
OPENAI_TIMEOUT_SECONDS=30
OPENAI_MAX_OUTPUT_TOKENS=256
OPENAI_JSON_MODE=true
```

Keep provider keys in `.env`, never in source control. Set `AI_ENABLED=true` (or the legacy `GEMINI_ENABLED=true`) to turn AI on. With AI disabled or no key, generation returns `503`; listing and reviewing stored suggestions continue to work. Tests mock the provider and do not require a real key.

### Allowed categories

`Web Design`, `Web Development`, `SEO`, `Paid Advertising`, `Social Media`, `Branding`, `Content Marketing`, `General Inquiry`, `Other`.

### Behavior and safety

- Only company, source, and message are sent to Gemini. Lead name, email, and phone are never included.
- Basic PII redaction removes email addresses, phone numbers, SSNs, and the lead's own name from outbound company/message text.
- Lead content is treated as untrusted data, and the model is instructed to classify only and ignore embedded instructions. These are mitigations; the app does not deterministically detect or block prompt-injection text.
- Gemini must return JSON matching the approved category enum and a non-empty summary of at most 500 characters. Unknown categories, extra fields, malformed JSON, and oversized summaries are rejected.
- Provider errors return safe generic messages. API keys, prompts, raw provider responses, and raw exceptions are never logged or returned.
- A database-backed lease prevents concurrent generation requests for the same lead. Stale leases expire automatically.
- Accept/reject actions use atomic conditional updates and record the reviewing staff user. Repeated review actions return `409`.
- Lead details paginate suggestion history 10 at a time, newest first, so older pending suggestions remain reviewable.
- No automatic retries are performed.

### AI API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/leads/{lead_id}/ai-suggestions` | Generate and store a suggestion |
| `GET` | `/api/leads/{lead_id}/ai-suggestions` | List stored suggestions |
| `POST` | `/api/ai-suggestions/{id}/accept` | Accept a pending suggestion |
| `POST` | `/api/ai-suggestions/{id}/reject` | Reject a pending suggestion |

All AI endpoints require staff authentication.

### Suggested replies

Staff can trigger optional Gemini draft replies from the lead detail page. Generated drafts are stored with the original model output and an editable draft. Staff can save edits, accept, or reject a draft. Nothing is sent automatically: acceptance only records the review decision, and no outbound message is created. Accepting or rejecting a draft does not change canonical lead fields.

Suggested replies use the same safety controls as categorization: only redacted company, source, message, and lead status are sent to Gemini; the content is treated as untrusted; provider failures and invalid output return safe generic errors; and keys, prompts, PII, and raw provider responses are never logged or returned.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/leads/{lead_id}/ai-reply-suggestions` | Generate and store a draft reply |
| `GET` | `/api/leads/{lead_id}/ai-reply-suggestions` | List stored reply suggestions |
| `PATCH` | `/api/ai-reply-suggestions/{id}` | Edit a pending reply draft |
| `POST` | `/api/ai-reply-suggestions/{id}/accept` | Accept a pending reply, optionally with edited text |
| `POST` | `/api/ai-reply-suggestions/{id}/reject` | Reject a pending reply |

All suggested-reply endpoints require staff authentication.

## Project Principles

- Use synthetic demonstration data.
- Validate inputs and handle errors explicitly.
- Protect staff-only endpoints with authentication.
- Keep secrets in environment variables, never in source control.
- Test important workflows before describing them as complete.
- Do not claim client results or production readiness without evidence.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
