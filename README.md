# FastFlex LeadFlow

**Capture every lead. Automate every follow-up. Convert opportunities into clients.**

FastFlex LeadFlow is a portfolio project exploring how small marketing and digital agencies can centralize incoming enquiries and manage their lead follow-up process.

> **Development status:** MVP in progress. Backend foundation, public capture, and authentication (M1–M3) are complete; the React dashboard (M4) is in review.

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
- Optional AI-assisted lead categorization and summaries

## Proposed Technology Stack

| Component | Technology |
|---|---|
| Frontend | React + Vite |
| Backend | Python + FastAPI |
| Database | PostgreSQL |
| Validation | Pydantic |
| Automation | n8n |
| AI integration | Gemini API (optional phase) |
| Testing | pytest |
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
| M4 | Agency dashboard | In review |
| M5 | Notifications and follow-up automation | Planned |
| M6 | AI-assisted lead features | Planned |
| M7 | Deployment, testing and documentation | Planned |

See the repository's GitHub Milestones and Issues for implementation tasks.

## Running Locally

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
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

The dashboard runs at http://localhost:5173. The backend allows this origin via `CORS_ORIGINS`.

## Frontend Decisions

- **Token storage:** the JWT is stored in `localStorage` so staff stay signed in across browser restarts. This is a deliberate MVP trade-off; a hardening pass (M7) can move to httpOnly cookies.
- **Language:** the frontend uses JavaScript (JSX) rather than TypeScript to keep M4 focused. A TypeScript migration can be evaluated during M7.

## Project Principles

- Use synthetic demonstration data.
- Validate inputs and handle errors explicitly.
- Protect staff-only endpoints with authentication.
- Keep secrets in environment variables, never in source control.
- Test important workflows before describing them as complete.
- Do not claim client results or production readiness without evidence.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
