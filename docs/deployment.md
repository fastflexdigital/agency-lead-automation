# Deployment

FastFlex LeadFlow can run as three containers: FastAPI, PostgreSQL, and an nginx-served React frontend. The backend applies Alembic migrations on startup and exposes separate liveness and readiness checks.

## Live deployment (Render)

The public demo is deployed from `render.yaml` to Render's free tier in Ohio:

| Resource | URL |
|---|---|
| Web app (static site) | https://fastflex-leadflow-web-xzxq.onrender.com |
| API (Docker web service) | https://fastflex-leadflow-api-xzxq.onrender.com |
| API docs | https://fastflex-leadflow-api-xzxq.onrender.com/docs |

Environment notes:

- `AI_ENABLED=true`, `AI_PROVIDER=gemini`, and `GEMINI_MODEL=gemini-3.5-flash-lite`. The provider key is supplied at deploy time via `GEMINI_API_KEY` (`sync: false`) and is never committed. The OpenAI-compatible path (`AI_PROVIDER=openai`, e.g. NVIDIA NIM) remains supported but is not used for the public demo because requests timed out from Render's network.
- `SEED_ADMIN_*` values are supplied at deploy time and are not committed to the repository.
- Migrations run from the container entrypoint with a retry loop, and the admin user is seeded idempotently on startup.

Known free-tier limitations:

- The web service sleeps after 15 minutes of inactivity and takes about a minute to wake up.
- The free PostgreSQL database expires 30 days after creation, with a 14-day grace period to upgrade.
- There is no shell or one-off job access, so migrations and seeding run at startup.
- External n8n workflows are deferred; the in-app outbox and dispatcher are implemented and events persist until an external webhook is configured.

Live verification: `/api/health` and `/api/ready` return OK, login with the seeded admin works, public lead capture creates leads, the dashboard renders counts, and AI categorization plus suggested replies return Gemini results. Screenshots are in [`docs/screenshots`](screenshots/).

## Docker Compose quick start

```powershell
Copy-Item .env.example .env
# Edit .env and replace POSTGRES_PASSWORD and JWT_SECRET_KEY.
docker compose up --build -d
docker compose exec backend python create_admin.py --email admin@example.com --password "ChangeMe123!" --name "Admin" --role Admin
```

Open:

- Frontend: http://localhost:8080
- API docs through nginx: http://localhost:8080/docs
- API directly: http://localhost:8000/docs

The frontend uses same-origin API requests through nginx by default. Set `VITE_API_BASE_URL` only when the API is served from a different origin, and rebuild the frontend image after changing it.

Stop the stack without deleting the database:

```powershell
docker compose down
```

Delete the database volume as well:

```powershell
docker compose down -v
```

## Required environment

| Variable | Purpose |
|---|---|
| `POSTGRES_DB` | PostgreSQL database name. Defaults to `fastflex`. |
| `POSTGRES_USER` | PostgreSQL user. Defaults to `fastflex`. |
| `POSTGRES_PASSWORD` | Required PostgreSQL password. |
| `JWT_SECRET_KEY` | Required signing secret. Production rejects the development default and secrets shorter than 32 characters. |
| `DATABASE_URL` | Set automatically by Compose. Production requires PostgreSQL, not SQLite. |
| `CORS_ORIGINS` | Comma-separated browser origins allowed to call the API directly. |
| `PUBLIC_BASE_URL` | Public origin used to build signed n8n callback URLs. |
| `VITE_API_BASE_URL` | Frontend API origin. Leave empty for same-origin requests through nginx. |

Optional integrations:

| Variable | Purpose |
|---|---|
| `N8N_WEBHOOK_URL` | n8n webhook that receives lead and follow-up events. |
| `N8N_CALLBACK_SECRET` | Secret used to sign and verify follow-up callback URLs. |
| `DISPATCH_ENABLED` | Enables the in-process outbox dispatcher. Defaults to `true`. |
| `AI_ENABLED` | Enables optional AI categorization and reply generation. |
| `AI_PROVIDER` | `gemini` or `openai` (OpenAI-compatible, e.g. NVIDIA NIM). Defaults to `gemini`. |
| `GEMINI_ENABLED` | Legacy enable flag, equivalent to `AI_ENABLED` for the Gemini provider. |
| `GEMINI_API_KEY` | Required when `AI_PROVIDER=gemini` and AI is enabled. |
| `GEMINI_MODEL` | Gemini model name. Defaults to `gemini-3.5-flash-lite`. |
| `OPENAI_API_KEY` | Required when `AI_PROVIDER=openai` and AI is enabled. |
| `OPENAI_MODEL` | OpenAI-compatible model name, e.g. `minimaxai/minimax-m3.1-flash`. |
| `OPENAI_API_BASE_URL` | OpenAI-compatible base URL. Defaults to `https://integrate.api.nvidia.com/v1`. |
| `SEED_ADMIN_EMAIL` | Optional admin email seeded by the container entrypoint on startup. |
| `SEED_ADMIN_PASSWORD` | Optional admin password used by the startup seed. |
| `SEED_ADMIN_NAME` | Optional display name for the seeded admin. |
| `SEED_ADMIN_ROLE` | Optional role for the seeded admin. The script defaults to `Staff` when unset. |

Use `backend/.env.example` for the complete backend configuration reference. Compose maps the deployment subset in `compose.yaml`.

## Production validation

Production startup fails fast when:

- `DATABASE_URL` is missing or uses SQLite.
- `JWT_SECRET_KEY` is the development default or shorter than 32 characters.
- `CORS_ORIGINS` is empty or contains a wildcard.
- `AI_ENABLED=true` without the matching provider key (`GEMINI_API_KEY` for `AI_PROVIDER=gemini`, `OPENAI_API_KEY` for `AI_PROVIDER=openai`; legacy `GEMINI_ENABLED=true` also counts as enabled).

Keep secrets in the hosting provider's secret manager. Do not commit `.env` files.

## Migrations

The backend entrypoint runs `alembic upgrade head` before starting Uvicorn. Set `RUN_MIGRATIONS=false` if migrations are managed by a separate deployment job. The entrypoint retries a failed migration up to `MIGRATION_MAX_ATTEMPTS` times (default 10) with a 5-second delay, which covers a database that is still provisioning at startup. The Render Blueprint raises the budget to 30 attempts (about 2.5 minutes) because a newly created free PostgreSQL instance takes time to accept connections.

Run migrations manually:

```powershell
docker compose exec backend alembic upgrade head
docker compose exec backend alembic current
```

Run the in-process dispatch worker in exactly one backend instance. Do not scale the backend to multiple replicas without moving outbox dispatch to a separate worker or adding distributed coordination.

## Health checks

- `GET /api/health` is a liveness check. It returns `200` while the process is running.
- `GET /api/ready` is a readiness check. It returns `503` when the database cannot be reached.

The backend image checks `/api/ready`; the frontend image checks `/healthz`.

## Render deployment (Ohio, free tier)

The public demo runs on Render's free tier in the `ohio` region:

| Resource | Render service | Plan | Monthly compute |
|---|---|---|---:|
| Frontend | Static Site | Free | $0 |
| Backend | Docker Web Service | `free` | $0 |
| Database | PostgreSQL | `free` | $0 |

No payment method is required. The free tier imposes limits that shape how the deployment is configured:

- Free web services have no shell access and no one-off jobs, so the admin user is seeded by the container entrypoint instead of a manual command.
- Free web services do not support `preDeployCommand`, so migrations run from the container entrypoint on startup with a retry loop.
- Free PostgreSQL has a fixed 1 GB disk and cannot change `diskSizeGB` or `storageAutoscalingEnabled`.
- The free web service spins down after 15 minutes of inactivity and takes roughly one minute to spin back up. The first request after idle may show Render's loading page.
- The free PostgreSQL instance expires 30 days after creation, with a 14-day grace period to upgrade before Render deletes the database and its data.
- Free web services share a 750 free instance-hour allowance per workspace per month. Spun-down services do not consume hours; exhausting the allowance suspends all free web services until the next month.

The region and database name/user cannot be changed after creation. Confirm the region and service names before applying the Blueprint.

`render.yaml` defines the deployment but does not create anything until it is synced in Render. Do not sync it until the configuration is approved.

### Render environment variables

| Variable | Source | Notes |
|---|---|---|
| `ENVIRONMENT` | Blueprint value | Set to `production`. |
| `DATABASE_URL` | Render PostgreSQL `connectionString` | Internal private URL. The app normalizes `postgres://` and `postgresql://` to the installed `psycopg` driver. |
| `JWT_SECRET_KEY` | Render generated value | 256-bit base64 secret, satisfies the production minimum. |
| `CORS_ORIGINS` | Frontend `RENDER_EXTERNAL_URL` | The static site origin is the only allowed browser origin. |
| `PUBLIC_BASE_URL` | Backend `RENDER_EXTERNAL_URL` | Used for signed n8n callback URLs. |
| `RUN_MIGRATIONS` | Blueprint value | Set to `true`; the entrypoint runs `alembic upgrade head` on startup. |
| `MIGRATION_MAX_ATTEMPTS` | Blueprint value | Startup retry budget when the database is not yet reachable. |
| `SEED_ADMIN_EMAIL` | Render secret prompt | Admin login email. Leave empty to skip seeding. |
| `SEED_ADMIN_PASSWORD` | Render secret prompt | Admin login password. Leave empty to skip seeding. |
| `SEED_ADMIN_NAME` | Blueprint value | Display name for the seeded admin. |
| `SEED_ADMIN_ROLE` | Blueprint value | Role for the seeded admin. |
| `AI_ENABLED` | Blueprint value | Set to `true` for the AI demo. |
| `AI_PROVIDER` | Blueprint value | `openai` for the NVIDIA NIM deployment. |
| `OPENAI_API_KEY` | Render secret prompt | Required before the backend can start when AI is enabled. |
| `OPENAI_MODEL` | Blueprint value | `minimaxai/minimax-m3.1-flash`. |
| `OPENAI_API_BASE_URL` | Blueprint value | `https://integrate.api.nvidia.com/v1`. |
| `OPENAI_JSON_MODE` | Blueprint value | `true` requests JSON output; set `false` if the model rejects `response_format`. |
| `VITE_API_BASE_URL` | Backend `RENDER_EXTERNAL_URL` | Baked into the static build. Rebuild the static site after changing it. |

The entrypoint seeds the admin user on every start using `create_admin.py --if-missing`, so restarts and spin-downs never fail on an existing account and never overwrite a changed password.

n8n is deferred for the first deployment. Verify the notification and automation behavior implemented inside the application, and document external n8n/outbound workflow verification as a limitation. Add `N8N_WEBHOOK_URL` and `N8N_CALLBACK_SECRET` in the Render Dashboard only when an external workflow is ready to test. Setting `N8N_CALLBACK_SECRET` as a generated secret is recommended when enabling callbacks.

The database uses an empty external IP allow list, so it accepts only private connections from the Render backend in the same region. Free-tier services have no shell, so administrative SQL runs from a local PostgreSQL client over a temporary allow-list entry or from the application's own endpoints.

### Render deployment order

1. Review `render.yaml`, the service names, region, plans, and the free-tier limits above.
2. Create the Blueprint from the repository's `main` branch and supply `OPENAI_API_KEY`, `SEED_ADMIN_EMAIL`, and `SEED_ADMIN_PASSWORD`.
3. Wait for the database, backend startup migrations, health check, and static build to complete.
4. Verify `/api/health`, `/api/ready`, login, lead capture, dashboard, AI categorization, suggested replies, notifications, and logs.
5. Test the AI provider integration immediately after deployment. If requests fail with a region, model, or `response_format` error, investigate before completing the release checks (set `OPENAI_JSON_MODE=false` if the model rejects JSON mode).

Public registration is not implemented. Production verification uses login with the seeded admin account.

### Free-tier limitations to record before release

- The database expires 30 days after creation and is deleted after the 14-day upgrade grace period. Treat the demo data as disposable and capture screenshots before expiry.
- The backend sleeps after 15 minutes idle and needs about a minute to wake. Demo recordings should allow for the loading page.
- No backups exist for the free database. Export anything worth keeping.

## Hosting notes

The stack is host-neutral:

- Use a managed PostgreSQL service or the included PostgreSQL container with a persistent volume.
- Terminate TLS at the hosting load balancer or reverse proxy.
- Set `CORS_ORIGINS` and `PUBLIC_BASE_URL` to the public HTTPS origins.
- Run migrations before or during backend startup.
- Keep the frontend and API on the same origin where possible to simplify CORS and cookies.
- A single backend instance is recommended for the current in-process dispatcher design.
- Configure backups and restore testing for PostgreSQL before using real agency data.
- Set `ENVIRONMENT=production` in production so startup validation is enforced.

## Continuous integration

GitHub Actions runs:

- Backend migration upgrade/check/downgrade cycle.
- Backend tests with an 85% coverage floor.
- Frontend tests with coverage thresholds and a production build.
- Backend and frontend Docker image builds.
- Docker Compose configuration validation.
