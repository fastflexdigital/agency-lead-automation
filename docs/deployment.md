# Deployment

FastFlex LeadFlow can run as three containers: FastAPI, PostgreSQL, and an nginx-served React frontend. The backend applies Alembic migrations on startup and exposes separate liveness and readiness checks.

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
| `GEMINI_ENABLED` | Enables optional AI categorization and reply generation. |
| `GEMINI_API_KEY` | Required when Gemini is enabled. |
| `GEMINI_MODEL` | Gemini model name. Defaults to `gemini-2.5-flash`. |

Use `backend/.env.example` for the complete backend configuration reference. Compose maps the deployment subset in `compose.yaml`.

## Production validation

Production startup fails fast when:

- `DATABASE_URL` is missing or uses SQLite.
- `JWT_SECRET_KEY` is the development default or shorter than 32 characters.
- `CORS_ORIGINS` is empty or contains a wildcard.
- `GEMINI_ENABLED=true` without `GEMINI_API_KEY`.

Keep secrets in the hosting provider's secret manager. Do not commit `.env` files.

## Migrations

The backend entrypoint runs `alembic upgrade head` before starting Uvicorn. Set `RUN_MIGRATIONS=false` if migrations are managed by a separate deployment job.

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

## Render deployment (Ohio)

The first persistent public demo is planned on Render in the `ohio` region:

| Resource | Render service | Plan | Monthly compute |
|---|---|---|---:|
| Frontend | Static Site | Free | $0 |
| Backend | Docker Web Service | `0.5c-512mb` | $7 |
| Database | PostgreSQL | `0.1c-256mb` | $6 |

The workspace stays on Render Hobby ($0/month). The reference compute total is $13/month before tax. The Blueprint sets `diskSizeGB: 1` to avoid the plan's larger default disk. Current storage pricing is $0.30/GB-month, so budget at most about $13.30/month if that 1 GB is not included. Hobby includes 5 GB of outbound bandwidth per month; additional bandwidth is $0.15/GB.

The region and database name/user cannot be changed after creation. Confirm the region and service names before applying the Blueprint.

`render.yaml` defines the deployment but does not create anything until it is synced in Render. Do not sync it until the configuration and monthly cost are approved.

### Render environment variables

| Variable | Source | Notes |
|---|---|---|
| `ENVIRONMENT` | Blueprint value | Set to `production`. |
| `DATABASE_URL` | Render PostgreSQL `connectionString` | Internal private URL. The app normalizes `postgres://` and `postgresql://` to the installed `psycopg` driver. |
| `JWT_SECRET_KEY` | Render generated value | 256-bit base64 secret, satisfies the production minimum. |
| `CORS_ORIGINS` | Frontend `RENDER_EXTERNAL_URL` | The static site origin is the only allowed browser origin. |
| `PUBLIC_BASE_URL` | Backend `RENDER_EXTERNAL_URL` | Used for signed n8n callback URLs. |
| `RUN_MIGRATIONS` | Blueprint value | Set to `false`; migrations run through `preDeployCommand`. |
| `GEMINI_ENABLED` | Blueprint value | Set to `true` for the AI demo. |
| `GEMINI_API_KEY` | Render secret prompt | Required before the backend can start. |
| `GEMINI_MODEL` | Blueprint value | Defaults to `gemini-2.5-flash`. |
| `VITE_API_BASE_URL` | Backend `RENDER_EXTERNAL_URL` | Baked into the static build. Rebuild the static site after changing it. |

n8n is deferred for the first deployment. Verify the notification and automation behavior implemented inside the application, and document external n8n/outbound workflow verification as a limitation. Add `N8N_WEBHOOK_URL` and `N8N_CALLBACK_SECRET` in the Render Dashboard only when an external workflow is ready to test. Setting `N8N_CALLBACK_SECRET` as a generated secret is recommended when enabling callbacks.

The database uses an empty external IP allow list, so it accepts only private connections from the Render backend. Use the Render Shell or a one-off Render job for administrative commands.

### Render deployment order

1. Review `render.yaml`, the service names, region, plans, and monthly cost.
2. Create the Blueprint from the repository's `main` branch and supply `GEMINI_API_KEY`.
3. Confirm the paid PostgreSQL and web service plans before syncing.
4. Wait for the database, pre-deploy migrations, backend health check, and static build to complete.
5. Open a backend Render Shell and create the initial user:

```powershell
python create_admin.py --email admin@example.com --password "ChangeMe123!" --name "Admin" --role Admin
```

6. Verify `/api/health`, `/api/ready`, login, lead capture, dashboard, AI categorization, suggested replies, notifications, and logs.
7. Test the Gemini integration immediately after deployment. If requests fail with a region or location error, investigate before completing the release checks.

Public registration is not implemented. Production verification uses login with the seeded admin/user account.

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
