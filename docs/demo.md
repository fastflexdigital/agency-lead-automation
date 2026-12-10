# Demo Walkthrough

Live demo: https://fastflex-leadflow-web-xzxq.onrender.com

The demo runs on Render's free tier. The first request after 15 minutes of inactivity can take about a minute while the service wakes up.

## Steps

1. **Sign in** with the seeded admin account. Credentials are supplied through the `SEED_ADMIN_*` environment variables and shared privately; they are not committed to the repository.
   ![Login](screenshots/01-login.png)
2. **Dashboard** — totals by status, latest leads, leads by source, and a 30-day trend.
   ![Dashboard](screenshots/02-dashboard.png)
3. **Leads** — search by name/email, filter by status and source, and sort.
   ![Leads](screenshots/03-leads.png)
4. **Lead details** — contact details, company, source, and message.
5. **AI assistance** — generate a categorization suggestion and a suggested reply (Accept / Save draft / Reject). Outputs use Gemini `gemini-3.5-flash-lite`.
   ![Lead details with AI](screenshots/05-lead-details-ai.png)
6. **Public capture** — `POST /api/public/leads` creates a lead that appears in the dashboard and leads list.

## API quick checks

```powershell
$api = "https://fastflex-leadflow-api-xzxq.onrender.com"
Invoke-RestMethod "$api/api/health"
Invoke-RestMethod "$api/api/ready"
```

Interactive API docs: https://fastflex-leadflow-api-xzxq.onrender.com/docs
