# FastFlex LeadFlow

**Capture every lead. Automate every follow-up. Convert opportunities into clients.**

FastFlex LeadFlow is a portfolio project exploring how small marketing and digital agencies can centralize incoming enquiries and manage their lead follow-up process.

> **Development status:** Planning / pre-MVP. Features described below are planned and are not yet implemented.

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
| M1 | Backend foundation and configuration | Planned |
| M2 | Public lead capture and validation | Planned |
| M3 | Authentication and lead management | Planned |
| M4 | Agency dashboard | Planned |
| M5 | Notifications and follow-up automation | Planned |
| M6 | AI-assisted lead features | Planned |
| M7 | Deployment, testing and documentation | Planned |

See the repository's GitHub Milestones and Issues for implementation tasks.

## Running Locally

Local setup instructions will be added as the backend and frontend are implemented.

## Project Principles

- Use synthetic demonstration data.
- Validate inputs and handle errors explicitly.
- Protect staff-only endpoints with authentication.
- Keep secrets in environment variables, never in source control.
- Test important workflows before describing them as complete.
- Do not claim client results or production readiness without evidence.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
