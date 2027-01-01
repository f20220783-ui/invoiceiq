# InvoiceIQ — Architecture and evaluation
## Executive summary
InvoiceIQ is an accounts-payable decision-support prototype that converts PDF invoices into traceable financial decisions, holds exceptions for human review and prepares approved invoices for a payment handoff. It never initiates payments. Its core design separates probabilistic document extraction from deterministic policy and financial commitments.

## Architecture
```mermaid
flowchart LR
 A[PDF intake and security gate] --> B[Native PDF text / OCR / optional AI extraction]
 B --> C[Evidence and field normalization]
 C --> D[Vendor, PO, arithmetic, duplicates, receipt and balance checks]
 D --> E{Policy decision}
 E -->|Eligible| F[Auto approval]
 E -->|Exception or threshold| G[Assigned reviewer and staged approval]
 G --> H[Transactional revalidation]
 H --> F
 F --> I[Payment readiness handoff]
 D --> J[(SQLite run and audit history)]
 G --> J
 I --> J
 J --> K[Dashboard, evaluation and monitor]
```
The app is a Python HTTP service with server-side financial validation, SQLite transactions, a responsive JavaScript UI and optional extraction provider. The original PDF and evidence are preserved with each run. AI cannot approve an invoice. Exact duplicates are blocked; near matches are held for explicit review. Approval rechecks current PO commitment and receipt limits.

## Evaluation and reproducibility
Run `python src/benchmark_v2.py` from the repository in an isolated test environment (Windows OCR is used for the scanned fixture; results vary by OS). The bundled dated JSON is the measured offline run, not a forecast. The earlier 36-run benchmark remains accessible for historical comparison.

| Metric | Offline synthetic result |
|---|---:|
| Matched initial decisions | 42 / 42 |
| Exact labelled field slots (including correct blanks) | 420 / 420 |
| Automatic approvals (expected / actual) | 10 / 10 |
| Withheld (expected / actual) | 32 / 32 |
| False automatic approvals | 0 / 32 |
| Median local processing time | 94.05 ms |
| Nearest-rank p95 | 124.57 ms |
| Maximum (OCR fixture) | 3,420.76 ms |

AI was disabled. 41 fixtures used native PDF text and one used Windows OCR. This is a small constructed dataset, not an independent external test set or real-world accuracy estimate. No hosted or live-model latency is claimed.

Separate 12-invoice batch runs: one worker took 1.368 s (8.77 invoices/s, p95 136.65 ms); two workers took 1.383 s (8.67 invoices/s, p95 314.79 ms). No throughput benefit was observed under this setup; no causal inference is made. The engine measurements exclude network and hosting cold starts.

## Business value and controls
InvoiceIQ can reduce repetitive extraction and reconciliation while preserving review on missing or conflicting evidence. Reported duplicate face value and PO exposure are flagged amounts, not realized savings. Three-way matching is demonstrated with a dedicated receipt-controlled synthetic PO. Actual savings, field accuracy and handling-time improvements require an AP-team pilot with a measured manual baseline and independently labelled real invoices.

## Deployment and security
Live public instance: https://invoiceiq.tail8bd6ea.ts.net:10000/. This isolated synthetic-data workspace does not require login and has no live AI or mailbox credentials. The protected workspace can optionally use named login with fixed roles and separate mailbox integration. Only synthetic data should be used. Administrators in a protected workspace can download a consistent SQLite snapshot; the unencrypted file must be stored securely. Restore is an offline operation into a new path. No MFA, SSO, multi-tenancy, production malware screening or real ERP/payment integration is claimed.

## Technical references
- [USER_GUIDE.md](USER_GUIDE.md): application operation, financial controls, approvals, reports and email automation.
- [README.md](../README.md): setup, policies and limitations.
- [API.md](API.md): route and request reference.
- [benchmark_v2_results.json](../results/benchmark_v2_results.json): case-level and field-level results.
- [test_http.py](../src/test_http.py): end-to-end temporary-service checks.
- Evaluation page: reproducible benchmark and current-process operational metrics.

## Configuration and operational controls

- `HOST` and `PORT` configure the HTTP listener; `INVOICEIQ_DB` points to SQLite. Persist the Docker volume at `/data` and use HTTPS at the host.
- `DEMO_PASSWORD` enables HTTP Basic authentication (username `demo`). Optional `INVOICEIQ_USERS_JSON` maps named logins to fixed roles and salted PBKDF2-HMAC-SHA256 hashes. Generate account entries interactively using `python src/create_account.py`; keep the combined JSON exclusively in secret configuration. Sessions expire after eight hours or service restart. Alternatively configure unique role secrets `INVOICEIQ_ROLE_ANALYST`, `INVOICEIQ_ROLE_MANAGER`, `INVOICEIQ_ROLE_AUDITOR` and `INVOICEIQ_ROLE_ADMIN` for gated role switching.
- Optional model-assisted extraction uses `GEMINI_API_KEY` and `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) or an explicitly configured `OPENAI_API_KEY`. Provider availability and quota vary. Model-assisted evidence requires human confirmation; financial decisions remain deterministic.
- `INVOICEIQ_INGEST_TOKEN` enables the scoped email attachment route. Configure a dedicated mailbox and n8n using [EMAIL_AUTOMATION.md](EMAIL_AUTOMATION.md).
- `INVOICEIQ_RETENTION_REVIEW_DAYS` defaults to 90 (range 30–3650); this prompts retention review without automatic audit deletion. Backups are unencrypted and must be protected. Restore a trusted snapshot offline into a new path using `python src/restore_backup.py` (see its usage); set `INVOICEIQ_DB` before restarting.
- Default approval bands: below INR 25,000 eligible for auto-approval; INR 25,000–49,999.99 manager approval; INR 50,000 or more analyst then manager sign-off. Corrections and confirmed evidence require manager sign-off. The final transaction rechecks duplicate, PO, vendor, capacity and receipt limits.
- Default near-duplicate screening compares up to 500 approved same-vendor invoices in the same currency (85% identifier similarity, 2% amount difference, 7-day window). Policy changes are versioned and new runs pin their policy version. Mandatory financial controls cannot be bypassed.
- Transient AI errors receive up to three attempts with bounded backoff; failed/interrupted runs may be retried by an analyst up to twice per chain. SLA escalation is recorded after 24 hours while the process runs; no automatic approval or payments.
- Use an isolated database for repeatable testing. Previously deployed instances using the former flat layout must rebuild the Docker image before adopting the reorganized source; the public wrapper is now located at `src/public_demo.py` and its isolated database must remain at `/demo-data/demo.sqlite3`. Never mount the protected database into the public sandbox.
