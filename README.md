# InvoiceIQ — Accounts payable automation

**Live application (no login required):** https://invoiceiq.tail8bd6ea.ts.net:10000/

**[User guide / quick start](USER_GUIDE.md)** — [process invoices](USER_GUIDE.md#invoice-processing-and-evidence), [test financial controls](USER_GUIDE.md#financial-validation-scenarios), [approvals and exceptions](USER_GUIDE.md#exception-resolution-and-approval), [email automation](USER_GUIDE.md#email-automation-and-notifications), and [analytics and reports](USER_GUIDE.md#analytics-reports-and-audit).

The public instance uses an isolated synthetic ledger and rules-first extraction. Upload only non-confidential test PDFs (2 MB maximum). Live Gmail/n8n ingestion, external AI credentials and administrative changes remain in the separate authenticated workspace. Earlier Render deployment notes below are retained as historical context.


**Automation inbox:** email PDF intake, token-scoped n8n attachment endpoint,
internal decision/SLA notifications, manager-approved vendor drafts, and atomic
CSV/XLSX procurement import. See [EMAIL_AUTOMATION.md](EMAIL_AUTOMATION.md).

An invoice-to-decision prototype for accounts payable automation. It stores real PDF inputs and executes actual financial checks against a synthetic procurement registry. No payment is initiated. Not a production financial system.

## Start in under a minute

1. Install Python 3.11 or newer. Open a terminal in this directory.
2. Run `python app.py` and visit **http://127.0.0.1:8765**.
3. Choose **Process invoice** and upload a PDF or run a prepared example. The default SQLite database persists runs beside the source. To start an isolated test, use a new database path (`$env:INVOICEIQ_DB='isolated-test.db'` in PowerShell). Windows users can run `powershell -ExecutionPolicy Bypass -File start-local.ps1` to enter an optional API key securely for that session.

### Recommended document and AI support

- Run `python -m pip install -r requirements.txt` for general PDF text extraction. The built-in fallback is intentionally limited to simple text-layer PDFs, including the prepared inputs.
- Install Tesseract OCR and add it to PATH for scanned PDF extraction. Docker image includes both PyMuPDF and Tesseract. On Windows, if Poppler's `pdftoppm` is on PATH, built-in Windows OCR can also read image-only documents without another Python dependency. This Windows fallback was verified on the supplied scanned fixture. OCR is imperfect; incomplete evidence routes to Review.
- For optional model-assisted extraction, create a key in [Google AI Studio](https://aistudio.google.com/api-keys) on an eligible free-tier project without enabling paid billing. Set `GEMINI_API_KEY` in your environment; `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`. Free-tier eligibility, quota and model availability can change. Existing OpenAI integration is still supported when explicitly configured via `OPENAI_API_KEY`; no paid provider is required for the demo. No API key is included. The implementation requires exact source evidence and routes LLM-assisted fields to human confirmation. Never upload sensitive real financial documents into the shared demo; use synthetic fixtures only.

## Tests and sample inputs

`python -m unittest -v test_engine.py` runs isolated policy tests; `python demo.py` regenerates the text-layer fixtures. The image-only fixture is included. `python benchmark.py` executes 36 synthetic benchmark cases, saves detailed results to `benchmark_results.json`, and feeds the Evaluation tab. Benchmark results are specific to the test dataset and offline mode; do not present them as production accuracy or LLM accuracy.

| Input | Expected outcome |
|---|---|
| Standard invoice | Approved, INR 9,440.00 committed |
| Resubmitted invoice | Rejected, same vendor/invoice key despite different PDF |
| Maintenance instalment 1 | Approved INR 59,000.00 |
| Maintenance instalment 2 | Approved INR 35,400.00; remaining INR 5,600.00 |
| Excess instalment | Review; exceeds remaining balance by INR 6,200.00 |
| Missing PO reference | Review; multiple candidates |
| Incorrect invoice total | Review; arithmetic does not reconcile |
| Alternate layout with itemization | Approved; line-item reconciliation and discount pass |
| Line-item quantity discrepancy | Review; line item quantity × price doesn't reconcile |
| Image-only scanned invoice | OCR / Review; no explicit PO reference |
| Unstructured invoice (AI-assisted) | Review with supported AI fields if API key supplied; otherwise Review with missing fields |

Use a fresh DB for each complete test sequence. Every sample is a real PDF processed by the same worker as an uploaded document. Reviewer confirmation of missing PO references or AI evidence is an explicit recorded action, not a blind override: unresolved controls block approval, and the worker rechecks approval and PO balance inside a transaction before committing. Rejecting an exception requires a reason. Decision JSON and original PDF are available from the run detail.

## Design choices

SQLite stores purchase orders, vendors, source documents, run records and event evidence. Amounts are stored in integer paise. An immediate SQLite transaction serializes the duplicate check, remaining balance check and approval commitment, avoiding double approval in concurrent runs. The web interface polls actual persisted events; it does not simulate execution. PO approval requires exact reference, approved vendor name/ID, matching currency, valid date, arithmetic, and remaining authorized amount. Missing references and unmatched vendor details remain exceptions. Zero overbilling tolerance is an explicit demo assumption. Partial instalments are allowed. No automatic payments or production audit-compliance claims.

## Deployment

Build a Docker container using `docker build -t invoiceiq .`; run `docker run --rm -p 8765:8765 -v invoiceiq-data:/data invoiceiq`. Visit http://127.0.0.1:8765. A Docker-capable host can deploy the repository using its Dockerfile; configure HTTP port 8765 (or the host's PORT), persistent storage at /data, and optional secret environment variables. `DEMO_PASSWORD` enables the demo's HTTP Basic authentication (username `demo`) and `/health` stays available for health checks. Use HTTPS on the host. This prototype is single-user demo software and does not have individual user-level roles, malware scanning or production email integrations. Do not use real invoices.

### Alternative Render deployment via GitHub

1. Create a private GitHub repository. Upload the **contents** of the InvoiceIQ folder (Dockerfile must be at the repository root), not the ZIP itself. Do not upload database files, logs, keys or .env files.
2. In Render, create a Web Service and connect your GitHub repository. Choose Docker runtime and a suitable instance plan. Set Health Check Path to `/health`.
3. Enable `DEMO_PASSWORD` with a unique password. Add `GEMINI_API_KEY` as a secret environment variable only, if available; `GEMINI_MODEL` is optional. Never commit the key. Choose a free-tier project without billing enabled to avoid paid usage. The service still works without an AI key.
4. Deploy. The Docker image installs general PDF and OCR support. Test the generated HTTPS URL from a different browser or device, including sample upload, history and review decisions. Keep access credentials private in protected deployments.
5. Render free instances can sleep and use ephemeral disks; use a persistent disk on a supported paid plan if stable history across restarts is needed. Otherwise explain that demo data resets after restarts. Verify start-up and service health before sharing a hosted instance.

## Verified deployment and remaining work

- [Live InvoiceIQ demo](https://invoiceiq-case-study.onrender.com/) was previously deployed on Render Free. HTTPS health check, PyMuPDF extraction, Tesseract OCR and Gemini-assisted extraction were observed on the hosted service. The unstructured synthetic invoice yielded 10/10 extracted fields with source excerpts and required human review. The offline benchmark is separate and does not measure actual API calls.
- Improve richer vendor-specific line-item extraction, document parsing, multi-currency policy, access controls and integrations before production use.

## Intelligence workspace

The monochrome workspace (deep graphite by default, with a persistent light/dark toggle) includes a live overview, multi-PDF queue, searchable audit ledger and CSV export. **Guided demo** runs a real synthetic arithmetic exception without committing PO value. **Risk radar** displays recorded control outcomes, not fraud probabilities; click a cell to inspect its run. The **document evidence studio** compares the original PDF with extracted values and reports source-excerpt presence, not calibrated model confidence. **System architecture** exposes actual persisted pipeline events. **Invoice copilot** offers deterministic ledger summaries and optional Gemini synthesis of aggregate controls and balances; it never changes financial decisions. Use synthetic documents only, and do not enter credentials or private data in copilot questions. Gemini findings must be checked against the deterministic evidence. The demo's free hosting remains ephemeral.

## Enterprise extension

- **Financial impact:** latest 100 recorded runs; INR approved value, duplicate face value flagged, non-duplicate excess over PO balance, auto-approval rate and processing median. These figures are flagged exposures, not realized savings; they must not be added together as a savings estimate.
- **Vendor intelligence and notifications:** current vendor-level run counts, exception rates, authorized and committed values, with run evidence; local-browser read state for recent completed outcomes. No outbound email or push alerts.
- **What-if simulator:** read-only evaluation of selected financial controls; it excludes receipt checks and cannot approve or write to the ledger. The run-detail decision path explains actual recorded control outcomes.
- **Three-way matching:** dedicated synthetic receipt-controlled PO-5100 for Meridian Equipment, quantity ordered 10 / received 8, INR 1,000 unit price. Checks invoice item, price and cumulative approved quantity inside the financial commitment transaction. The original POs retain their original policy; this is a limited demonstrator, not a full ERP integration. Try receipt-ok, receipt-excess and receipt-price on a fresh ledger.
- **Anomaly explorer:** recorded exceptions plus informative outlier flags against at least five earlier approved INR invoices from the same vendor, using a median/MAD threshold. Anomalies never override approval controls.
- **Executive reporting:** PDF snapshot and CSV export from actual persisted runs; Reports are snapshots, not accounting statements.
- **Testing:** `python -m unittest test_engine test_advanced` runs the original controls plus receipt, cumulative quantity, impact, simulation and historical anomaly tests. The prior offline benchmark is unchanged and does not include the new receipt cases.

## Workflow and access control extension

The hosted worker now applies an additional approval policy after financial validation: amounts below INR 25,000 are eligible for automatic approval, INR 25,000–49,999.99 require manager approval, and INR 50,000 or more require analyst then manager sign-off. Corrections and reviewer-confirmed evidence require manager sign-off even below the threshold. No PO commitment is created before final approval. The final transaction rechecks approved vendor, matching PO, duplicate invoice, financial capacity and receipt availability.

- Roles: analyst intake/correction/first sign-off; manager final sign-off/readiness; admin registry/readiness; auditor read-only. The hosted synthetic demo permits easy persona switching with server-side permission checks. For credential-gated roles, configure unique secret environment values `INVOICEIQ_ROLE_ANALYST`, `INVOICEIQ_ROLE_MANAGER`, `INVOICEIQ_ROLE_AUDITOR`, `INVOICEIQ_ROLE_ADMIN` in addition to the existing demo gateway. Any one configured role secret activates gated mode, with unconfigured roles unavailable and unauthenticated role sessions read-only. Signed 8-hour role sessions expire on process restart. This is role-level demonstration, not individual identity management/SSO.
- Lifecycle: recent runs include approval stages, superseded revisions, 24-hour review SLA and estimated due dates using assumed net-30 terms; invoice payment terms are not extracted. Payment readiness is a recorded handoff, not payment or settlement.
- Corrections: authorized analyst can correct header extraction fields on a review invoice. Original source PDF and parsed line items remain immutable; a new run preserves the prior version, records before/after and revalidates. An approver must verify changes against the source.
- Procurement: authorized admin can create/update synthetic vendors and INR POs. Existing PO vendor/currency cannot change; authorized amount cannot fall below committed amount. Vendor name cannot be changed once invoice history exists. No deletion or real ERP integration.
- Audit: workflow events and before/after versions are append-only through supported application routes; original pipeline evidence remains in Audit history. No claim of tamper-proof storage.
- Test suite: `python -m unittest test_engine test_advanced test_workflow` runs the original financial tests, receipt/analytics tests and staged approval, role gating, correction, registry and readiness tests. Existing offline benchmark uses the original decision-only pipeline, not the revised hosted approval workflow. For the maintenance instalment 1 test, sign off as analyst then manager before testing the second instalment; switch back to analyst to process invoices.

## Critical invoice controls

- **Near duplicates:** the default policy compares against the latest 500 approved same-vendor invoices in the same currency. Normalized invoice identifiers, same-PO near matches (85% identifier similarity, 2% amount difference and 7-day window by default) are review signals, not probabilities. Exact duplicates remain blocked. Explicit distinct-invoice confirmation and manager sign-off are required before financial commitment; final sign-off checks again for newly approved duplicates.
- **Financial policy:** admin-only, versioned, validated settings govern approval thresholds, duplicate screening and stricter itemization/PO-reference requirements. A run pins its policy version; new versions apply to new processing runs. Mandatory financial and receipt controls cannot be bypassed. Changes include before/after values and a reason in audit history.
- **PDF evidence:** field evidence is located using exact source-text search and, for OCR documents, exact token-box matching on up to the first three pages when available. The highlighted preview is a derivative image; the original document is unchanged. Corrected or unlocated fields are explicitly reported without verified coordinates.
- **Recovery:** transient AI request errors receive at most three attempts with bounded backoff. Other API errors fail without repeated calls. Failed/interrupted runs and transient fallback reviews may be retried by an authorized analyst, preserving source and prior runs, up to two manual retries per chain. Startup recovery requires the prior database to persist; Render Free storage can reset.
- **Tests:** python -m unittest test_engine test_advanced test_workflow test_controls. The offline benchmark remains unchanged and does not measure these hosted controls.

## Security, review ownership and recovery

- Named authentication is opt-in: set INVOICEIQ_USERS_JSON to a JSON mapping of individual login IDs to fixed roles and salted PBKDF2-HMAC-SHA256 password hashes. Use create_account.py interactively to produce each account entry, then combine the entries in secret environment configuration (including an admin). Never commit that mapping. Server-side opaque sessions expire after 8 hours and are revoked on logout or service restart; role switching is blocked in named mode. Existing demo gateway and synthetic role switching remain unchanged until configured. Named accounts do not provide SSO, MFA or multi-tenant isolation; the authenticated workspace shares invoice records across its four roles. Only synthetic data should be entered in the public demonstration.
- Uploads validate PDF structure, encryption, page count, page dimensions and embedded attachments through PyMuPDF on Render. This is not malware scanning or a content-disarm service. Authentication applies to original PDF and evidence routes. Data retention review is configurable with INVOICEIQ_RETENTION_REVIEW_DAYS (90 default, 30–3650), without automatic deletion of audit records.
- Review ownership is integrated into Invoice Lifecycle and Approval Inbox. Manager/admin assign the current required role or a named individual with the required role. Named-mode assigned reviewers alone can perform that stage (manager/admin can reassign). Stage changes invalidate the previous assignment for routing purposes. An in-process worker records a one-time SLA escalation after 24 hours while the service runs; it never moves or approves an invoice automatically. Free service sleep pauses background work; escalation resumes on startup. No emails are sent.
- Admin Financial Policy includes an HTTPS download of a consistent SQLite database snapshot (source PDFs, audit history, procurement and policy records). Export is audited and capped at 100 MB; snapshots are not encrypted and must be stored securely. restore_backup.py verifies a trusted snapshot and writes to a new path, never overwriting existing data. Run the restore offline and set INVOICEIQ_DB to the recovered path before starting the app. This is portable manual backup/recovery, not continuously durable storage. Render Free's temporary filesystem may lose records on restart; permanent persistence requires a durable volume or a separately configured durable datastore. No paid plan or new infrastructure has been enabled.
- Test: python -m unittest test_engine test_advanced test_workflow test_controls test_ops.

## Evaluation and reliability
- Evaluation shows a reproducible current-policy benchmark of 42 synthetic decisions, 420 exact labelled field slots, approval confusion matrix, per-case results, measured local latency and a separate 12-invoice batch comparison. AI is disabled; these are offline synthetic results only. Re-run with python benchmark_v2.py.
- Operational monitor shows current process uptime, recent runs and errors, AI attempt outcomes and median processing time. It is not a historical uptime/SLA monitoring system.
- Full local suite: python -m unittest test_engine test_advanced test_workflow test_controls test_ops test_http
- See [ARCHITECTURE.md](ARCHITECTURE.md) for architecture, evidence and limitations; [API.md](API.md) for the route reference.
