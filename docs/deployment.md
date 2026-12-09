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
