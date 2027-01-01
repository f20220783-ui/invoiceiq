# InvoiceIQ

**Intelligent accounts payable automation**

InvoiceIQ converts incoming PDF invoices into traceable financial decisions. It extracts invoice data, validates against procurement records, routes exceptions to human reviewers, and prepares approved invoices for payment readiness. It does not initiate payments.

[Live application](https://invoiceiq.tail8bd6ea.ts.net:10000/) · [User guide](docs/USER_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [API reference](docs/API.md) · [Email automation](docs/EMAIL_AUTOMATION.md)

> The public application is a password-free, shared synthetic sandbox. Upload only non-confidential test PDFs (2 MB maximum). External AI, real mailbox integration and administrative writes are reserved for protected deployments.

## Features

- PDF ingestion, native extraction, OCR and optional AI-assisted extraction with source evidence.
- Vendor and purchase-order validation, arithmetic reconciliation, duplicate and near-duplicate screening, cumulative PO balance and three-way matching.
- Configurable approval policy, staged approvals, role-based access, correction/reprocessing, audit history and SLA monitoring.
- Email attachment intake via n8n, saved email ingestion, internal notifications and manager-approved vendor draft export in protected deployments.
- Procurement registry and CSV/XLSX import, payment readiness queue, analytical dashboards, what-if simulation and financial reports.
- Reproducible offline evaluation, operational monitoring, backup/recovery and a responsive light/dark interface.

## Project structure

```text
invoiceiq/
├── src/           # Application, financial engine, UI, utilities and test scripts
├── docs/          # User guide, architecture, API and email integration
├── automation/    # Importable n8n workflow (no credentials)
├── results/       # Measured benchmark outputs
├── samples/       # Synthetic PDFs and example email
├── Dockerfile
├── requirements.txt
└── README.md
```

## Start in under a minute

Clone the repository and run from its root using Python 3.11 or newer:

```bash
git clone https://github.com/f20220783-ui/invoiceiq.git
cd invoiceiq
python -m pip install -r requirements.txt
python src/app.py
```

Open **http://127.0.0.1:8765**. Choose **Process invoice**, upload a PDF or select a prepared example. SQLite persists runs in `src/invoiceiq.db` by default. Set `INVOICEIQ_DB` to a new path for an independent test ledger.

For scanned invoices install Tesseract OCR on PATH. On Windows, Poppler's `pdftoppm` plus the bundled Windows OCR script provides a fallback. Docker includes PyMuPDF and Tesseract. Optional AI credentials can be configured in the environment; Windows users can run `powershell -ExecutionPolicy Bypass -File src/start-local.ps1` to enter an optional Gemini key securely for the session. See [configuration and operational controls](docs/ARCHITECTURE.md#configuration-and-operational-controls).

### Docker

```bash
docker build -t invoiceiq .
docker run --rm -p 8765:8765 -v invoiceiq-data:/data invoiceiq
```

On a public host configure HTTPS, secure authentication and durable storage. Do not expose the unrestricted local service to the internet. The separate public sandbox has its own bounded controls and isolated database. See the [deployment and security notes](docs/ARCHITECTURE.md#deployment-and-security).

## Testing and evaluation

Run the isolated suite, regenerate synthetic fixtures, or reproduce the offline benchmark from the repository root:

```bash
python -m unittest discover -s src -p "test_*.py" -v
python src/demo.py
python src/benchmark.py
python src/benchmark_v2.py
```

| Metric | Extended offline benchmark |
|---|---:|
| Matched initial decisions | 42 / 42 |
| Exact labelled field slots | 420 / 420 |
| False automatic approvals | 0 / 32 withheld cases |
| Median processing time | 94.05 ms |
| p95 processing time | 124.57 ms |

The benchmark uses a small constructed synthetic dataset with AI disabled. These figures are measured offline, not production accuracy, hosted latency or realized financial savings. OCR results vary by installation.

[Extended benchmark results](results/benchmark_v2_results.json) · [Original benchmark results](results/benchmark_results.json) · [Evaluation methodology](docs/ARCHITECTURE.md#evaluation-and-reproducibility) · [Sample invoices](samples/) · [Fixture notes](docs/SAMPLES.md)

## Documentation

| Document | Contents |
|---|---|
| [User guide](docs/USER_GUIDE.md) | Application workflow, financial scenarios, approvals, analytics and troubleshooting |
| [Architecture and evaluation](docs/ARCHITECTURE.md) | Pipeline, financial guarantees and limitations, metrics, deployment and configuration |
| [API reference](docs/API.md) | HTTP endpoints, authorization and request conventions |
| [Email automation](docs/EMAIL_AUTOMATION.md) | Mailbox integration, n8n setup, inbound attachments and procurement import |
| [n8n workflow](automation/n8n-invoiceiq-workflow.json) | Inactive, importable workflow template |

## Scope and safety

InvoiceIQ is a decision-support prototype using synthetic procurement data. Financial commitments are checked transactionally; missing or conflicting evidence routes to review. No payment execution, production ERP integration, malware scanning, SSO, MFA or multi-tenant isolation is claimed. Use synthetic inputs only. Never commit API keys, mailbox credentials, databases or logs.

