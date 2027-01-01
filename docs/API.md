# API reference

For application workflows and examples, see the [InvoiceIQ user guide](USER_GUIDE.md). The protected deployment supports authenticated integration routes; the public sandbox disables credentialed intake and administrative writes.

Automation routes (see [EMAIL_AUTOMATION.md](EMAIL_AUTOMATION.md)):

| Method | Path | Purpose |
|---|---|---|
| GET | /api/integrations | Recent linked email runs and communication queue |
| POST | /api/email/upload | Analyst-only raw .eml intake (1–2 PDFs) |
| POST | /api/integration/email | Raw PDF, intake-only bearer token, X-Sender / X-Message-ID / X-Filename headers |
| POST | /api/communications/approve | Manager approval of a vendor draft; id and note |
| GET | /api/communications/export/{id} | Manager-only approved RFC822 draft |
| GET | /api/procurement/template | CSV headers and examples |
| POST | /api/procurement/preview | Admin-only raw CSV/XLSX, X-Filename; no writes |
| POST | /api/procurement/import | Admin-only atomic create-only import, X-Filename |
All application routes require the configured demo gateway or optional named authentication. Named users have fixed roles. The health route is public and does not establish readiness of external integrations. JSON POST bodies use application/json unless specified. The original PDF is returned through authenticated document/evidence routes.

| Method | Path | Purpose |
|---|---|---|
| GET | /health | Process health |
| GET | /api/dashboard | Recorded runs and financial summary |
| GET | /api/workflow | Lifecycle, assignments, role and readiness |
| GET | /api/intelligence | Invoice intelligence |
| GET | /api/advanced | Analytics and control insights |
| GET | /api/samples | Synthetic sample IDs |
| POST | /api/sample/{id} | Enqueue synthetic invoice (202; run ID) |
| POST | /api/upload | Raw PDF bytes, application/pdf (202; run ID) |
| GET | /api/run/{id} | Poll run, extraction and decision details |
| GET | /api/policy | Current validation policy |
| GET | /api/monitor | Current-process uptime; recent runs, failures, AI attempts and median |
| GET | /api/benchmark/v2 | Labelled offline test metrics and cases |
| GET | /api/benchmark | Historical decision-engine benchmark |
| GET | /api/report/csv | Results export |
| GET | /api/report/pdf | Executive PDF snapshot |
| GET | /api/backup | Admin-only consistent SQLite snapshot |
| POST | /api/auth/login | Named mode: username and password |
| POST | /api/auth/logout | End named session |
| POST | /api/workflow/role | Demo only: role (analyst, manager, auditor, admin) |
| POST | /api/workflow/assign | Manager/admin: id, owner, note |
| POST | /api/simulate | Read-only control simulation |
| POST | /api/copilot | Invoice analysis assistant |
| POST | /api/review/{id} | Review action; use UI workflow for action-specific inputs |

For example, submit synthetic sample happy, then poll /api/run/{id} until Processing changes to Approved, Review or Rejected. Authentication failures are 401, unauthorized actions 403, and invalid PDF requests 400. For all action-specific validation and request schemas, see app.py and workflow.py; the UI is the canonical supported workflow. Never put credentials in URLs or commit API keys.
