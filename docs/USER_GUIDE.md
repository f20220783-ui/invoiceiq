# InvoiceIQ — User guide

[Open InvoiceIQ (no login required)](https://invoiceiq.tail8bd6ea.ts.net:10000/) · [Project overview and local installation](../README.md) · [Architecture and evaluation](ARCHITECTURE.md) · [Email integration setup](EMAIL_AUTOMATION.md) · [API reference](API.md)

InvoiceIQ processes supplier invoices, validates extracted data against purchase orders and goods receipts, routes exceptions and approvals, and records the outcome in an audit ledger. It prepares approved invoices for downstream handoff; **it never initiates a payment**.

## Contents

- [Quick start](#quick-start)
- [Access and roles](#access-and-roles)
- [Invoice processing and evidence](#invoice-processing-and-evidence)
- [Financial validation scenarios](#financial-validation-scenarios)
- [Exception resolution and approval](#exception-resolution-and-approval)
- [Procurement and financial policy](#procurement-and-financial-policy)
- [Email automation and notifications](#email-automation-and-notifications)
- [Analytics, reports and audit](#analytics-reports-and-audit)
- [Evaluation and system health](#evaluation-and-system-health)
- [Troubleshooting and safety](#troubleshooting-and-safety)

## Quick start

1. Open the [live application](https://invoiceiq.tail8bd6ea.ts.net:10000/). The public workspace opens as a Finance Analyst; if another role is selected, use the role menu in the upper left to switch to Analyst.
2. On **Overview**, inspect historical invoice activity, decision mix, committed value and remaining procurement capacity.
3. Open **Process invoice**. Under **Prepared demo inputs**, run **Standard invoice** (or upload a synthetic PDF).
4. Watch the **Execution timeline** complete all eight stages. Open the decision/evidence panel to inspect the source PDF, extracted fields, controls and explanation.
5. If the Standard invoice was newly approved, run **Resubmitted invoice** to see duplicate prevention. Open **Overview**, **Audit history** and **Financial impact** to see the recorded outcomes.

**Shared ledger:** the public workspace already contains genuine synthetic test runs and is shared across visitors. A prepared invoice may already have been processed, in which case repeat processing can correctly be held or rejected. Existing PO commitments also affect later tests. Use the [What-if simulator](#analytics-reports-and-audit) for repeatable, read-only scenarios. For a fresh independent sequence use a separate local database as described in the [README](../README.md#start-in-under-a-minute). Do not reset shared data.

## Access and roles

| Operation | Analyst | Manager | Auditor | Procurement Admin |
|---|---|---|---|---|
| Inspect invoices and dashboards | Yes | Yes | Yes | Yes |
| Submit PDFs, review exceptions and correct fields | Yes | No | No | No |
| First-stage approval | Yes | No | No | No |
| Final manager approval | No | Yes | No | No |
| Assign reviewers | No | Yes | No | Yes |
| Mark approved invoices payment-ready | No | Yes | No | Yes |
| Modify registry / financial policy / export backup | No | No | No | Protected only |

Select the **workspace role** menu, choose a persona, click **Switch role** and navigate to the intended section. Role switching is for demonstration; in a named-user deployment the administrator assigns fixed roles and switching is disabled. Server-side permission checks still apply.

The [public application](https://invoiceiq.tail8bd6ea.ts.net:10000/) is a synthetic sandbox with a separate ledger, no live mailbox or model credentials, and restricted administrative actions. Upload at most **2 MB per PDF** (even if the generic upload card displays 10 MB), preferably one file at a time. Live mailbox attachment ingestion, saved-email processing, vendor draft approval/export, procurement writes, policy writes and database backup are disabled there. Those features are available in a separately configured protected instance. Read-only reports and the sample file download remain available.

## Invoice processing and evidence

### Submit a document

- In **Process invoice**, click **Drop invoice PDFs here** to browse or drag a synthetic invoice PDF onto the upload area.
- The general interface also accepts multiple PDFs into a batch queue; public processing is intentionally single-worker and capped. Wait for a run to complete before submitting another.
- Alternatively, click **Preview PDF** beside a prepared input to see the document, then **Run sample** to process it. Sample PDFs use the same pipeline as manually uploaded files. [Browse the sample inputs](../samples/).

### Read the execution result

| Stage | Purpose |
|---|---|
| Document ingestion | Validate the document and record its SHA-256 fingerprint |
| Document intelligence | Read the PDF text layer or apply OCR; optional AI is available only when configured |
| Structured extraction | Extract invoice number, date, vendor, PO, currency and amounts |
| Data validation | Check required fields, dates, arithmetic and item reconciliation |
| Vendor verification | Match the supplier against approved procurement data |
| PO matching | Match purchase order and check consistency or present candidate references |
| Financial controls | Detect duplicates, cumulative overspending and applicable receipt discrepancies |
| Decision | Approve, withhold for review, reject or record a processing error |

**Approved** means the financial controls and applicable approval policy passed, and the amount is committed to the matching PO. **Needs review** means a human decision, correction or staged approval is required; it is not a commitment. **Rejected** means the run was blocked. **Payment ready** is a recorded handoff, not money transferred.

In **Decision and evidence**, inspect the explanation, individual controls, line items, source-coverage information and PO balance. Select **Open original PDF** or **Highlight source evidence**; choose an extracted field and page to locate its source excerpt. A located excerpt is evidence of source support, not a calibrated confidence probability. Missing or corrected fields may have no verified coordinates. **Export decision JSON** saves the run-level evidence.

## Financial validation scenarios

These are expected outcomes on an isolated, freshly initialized ledger; live results are dependent on current approved commitments and previous runs. Existing successful and exception runs can be opened through **Audit history** without submitting a duplicate.

| Prepared input | What it demonstrates | Expected initial outcome |
|---|---|---|
| Standard invoice | INR 8,000 subtotal + INR 1,440 tax = INR 9,440; approved vendor and valid PO-1042 | Approved |
| Resubmitted invoice | Same vendor/invoice identifier after standard invoice approval | Rejected |
| Maintenance instalment 1 | INR 59,000 valid invoice against PO-1043 | Analyst then manager approval required |
| Maintenance instalment 2 | INR 35,400 valid invoice on the same PO | Manager approval required |
| Excess instalment | INR 11,800 proposed against only INR 5,600 remaining after both earlier instalments are fully approved | Review; INR 6,200 excess |
| Missing PO reference | Multiple candidate purchase orders | Review |
| Incorrect invoice total | Calculated INR 11,800 versus invoice INR 12,000 | Review |
| Alternate layout with itemization | Line items, alternate labels and discount reconciliation | Approved |
| Line-item quantity discrepancy | Quantity multiplied by unit price does not match a line amount | Review |
| Image-only scanned invoice | OCR and missing PO reference | Review |
| Receipt match - 4 components | PO-5100 item, ordered/received quantities and unit price match | Approved |
| Receipt mismatch - excess quantity | Quantity exceeds received/unbilled quantity | Review |
| Receipt mismatch - unit price | Invoice unit price differs from PO | Review |
| Near-duplicate baseline | Valid invoice used as comparison baseline | Approved |
| Near-duplicate altered identifier and amount | Similar ID, date, PO and amount after baseline approval | Review |
| Unstructured invoice (AI-assisted) | Optional AI extraction or conservative incomplete extraction fallback | Review |

For cumulative PO validation, start with PO-1043 authorized at INR 100,000. Complete instalment 1's analyst and manager stages, then instalment 2's manager stage. The committed amount becomes INR 94,400. The third invoice would exceed the INR 5,600 remaining balance, so it is withheld. Do not attempt to approve a genuine financial discrepancy by changing extracted fields to make the numbers fit.

For three-way matching, open **Three-way matching** to inspect the registered synthetic goods receipt and recorded run evidence. PO-5100 has 10 ordered units, 8 received units and INR 1,000 unit price. Approved quantities reduce the available unbilled receipt quantity. Other POs without a receipt requirement use the normal matching controls.

## Exception resolution and approval

### Review or correct extraction

1. Open **Exception queue** and select a review run.
2. Read the failed check and inspect the original PDF, source highlights and candidate POs. Use **Confirm PO & recheck** only if independent procurement evidence identifies the correct PO; this requires a documented reason and revalidation.
3. If an extracted header field is incorrect, choose **Correct extraction** as Analyst. Enter verified values and a reason, then submit. This creates an audited revision and retains the original PDF and original run. It does not correct the supplier's underlying invoice.
4. For a genuinely invalid invoice, use **Reject invoice** and record the reason. Request a corrected invoice through an appropriate external process. Reprocessing a corrected document is a new run.
5. If the run displays a retry option after an eligible processing failure, inspect the error, correct the cause and retry. Prior attempts remain recorded; retry limits apply.

### Staged approvals

Default policy: below INR 25,000 a valid invoice is eligible for automatic approval; INR 25,000 to under INR 50,000 requires Manager; INR 50,000 or more requires Analyst then Manager. Corrections and confirmed exceptions can require Manager even below those thresholds. Some exceptions block approval until resolved, regardless of amount.

- Go to **Approval inbox** as Analyst and select **Approve stage** on a run requiring Analyst review. Enter evidence and **Confirm sign-off**.
- Switch to Manager, reopen **Approval inbox**, inspect the run, and approve the final stage if justified. A final sign-off rechecks current financial and duplicate/receipt controls before commitment.
- In **Invoice lifecycle**, filter status and due date. Under **Review ownership**, Manager/Admin can select **Assign** or **Reassign** for an open review, select an eligible reviewer and save the reason. The displayed 24-hour review SLA and assumed 30-day terms are demo policy; an SLA escalation never bypasses approvals.
- In **Payment readiness**, Manager/Admin can select **Mark ready** on an approved invoice, enter a handoff note and confirm. Approved amount remains committed; the app records the handoff only.

See [Change history](#analytics-reports-and-audit) for actor, action, timestamps, reasons and before/after evidence.

## Procurement and financial policy

- **Procurement registry:** inspect vendors, PO IDs, authorized/committed amounts and available balances. Compare the PO and vendor recorded on an invoice.
- **Manage procurement (protected instance only):** switch to Procurement Admin. Create or update synthetic vendors and POs using the registry forms and document each change. Existing approved commitments prevent a PO limit from being reduced below the committed amount. Currency/vendor consistency is retained; no actual ERP is connected.
- **Financial policy:** inspect approval thresholds, near-duplicate rules and required validation settings. On a protected instance, Admin can save a valid new policy version with rationale. Core financial/receipt checks cannot be disabled; existing runs retain their evaluated version.
- **Spreadsheet intake (protected instance only):** open **Automation inbox** as Procurement Admin. Under **Procurement spreadsheet import** click **Download template**, fill synthetic vendor/PO rows, select CSV or XLSX, and choose **Validate & preview**. Inspect the proposed rows and click **Import records** only if correct. Preview does not write; a commit revalidates the full batch and is atomic. Existing IDs are not overwritten. [Spreadsheet format and limits](EMAIL_AUTOMATION.md#spreadsheet-limits).

## Email automation and notifications

The public application intentionally has no mailbox or outbound email credentials. The following workflows require a separate authorized local or protected deployment; do **not** use the password-free URL as the intake endpoint. No mailbox address, password or token is included in this repository.

### Option A — Process a saved email without connecting a mailbox

1. Start a protected/local InvoiceIQ instance using the [README](../README.md#start-in-under-a-minute).
2. As Analyst select **Automation inbox**. Click **Run sample email** to process the bundled synthetic email, or **Download sample** and use **Choose file** followed by **Process email** to import the saved .eml.
3. The saved message must include one or two supported invoice PDF attachments. InvoiceIQ extracts the attachments and subjects each to the same financial checks. Refresh the inbox, then open the resulting run to inspect the evidence.
4. Repeat the exact email to verify message/attachment idempotency: the existing run identifier is returned, not a second financial commitment.

Sample email: [example-invoice.eml](../samples/example-invoice.eml). In the public sandbox it may be downloaded for inspection, but email processing is disabled; extract or use the corresponding synthetic PDF input instead.

### Option B — Connect a mailbox with n8n

```mermaid
flowchart LR
 A[Dedicated test mailbox] --> B[n8n IMAP trigger]
 B --> C[Filter and split PDF attachments]
 C --> D[Authenticated InvoiceIQ intake API]
 D --> E[Invoice processing and controls]
 E --> F[Automation inbox and audit ledger]
```

1. Start an authenticated InvoiceIQ instance and an n8n instance that can reach it. Configure a dedicated synthetic-test mailbox, not a personal or real AP mailbox.
2. Generate a random token of at least 32 characters and configure it as the **INVOICEIQ_INGEST_TOKEN** secret in InvoiceIQ's protected service environment. Keep it out of Git, workflow exports, URLs and screenshots.
3. In n8n create a workflow and import [n8n-invoiceiq-workflow.json](../automation/n8n-invoiceiq-workflow.json) using **Import JSON** (or build the three nodes manually). Imported workflows are inactive and contain no connection credentials.
4. Open **Receive synthetic invoice email**. Configure the Email Trigger (IMAP) credential with the dedicated mailbox's supported IMAP authentication method (e.g. a provider-issued app password if applicable), host, TLS port and folder. For Gmail IMAP, use the provider's supported authentication and IMAP configuration. Use **Resolved** format and attachment retrieval. Connect the credential and test privately.
5. **Select PDF attachments** filters PDF attachments, creates one item per PDF and keeps stable message ID, sender and URL-encoded filename. Preserve these identifiers when retrying.
6. Open **Forward PDF to InvoiceIQ**. Set HTTP method to **POST**, URL to the protected application's endpoint `https://YOUR-INVOICEIQ-HOST/api/integration/email` (or `http://invoiceiq:8765/api/integration/email` when both containers are on the same private Docker network and the service resolves as invoiceiq). Never use an n8n container's own localhost to reach another container.
7. In **Authentication**, select **Generic Credential Type → Header Auth**, then create/select the Header Auth credential. Name: `Authorization`; value: `Bearer YOUR_TOKEN` (the same protected intake token). Save it in n8n credentials, not directly in the node or export.
8. Use `Content-Type: application/pdf`, `X-Sender`, `X-Message-ID` and `X-Filename` headers from the Code node. Send the body as binary data from field `data`. The supplied workflow already maps these headers and binary property.
9. Test the workflow, then send a fresh email with a synthetic PDF attachment from a separate test account. For example, subject **Test supplier invoice**, body **Synthetic invoice attached for validation; no payment due**, attachment **receipt-ok.pdf**. A new email may contain an invoice already approved, in which case the financial duplicate check correctly rejects it.
10. Inspect n8n's **Executions** and verify the IMAP, Code and HTTP nodes succeed. HTTP 202 with `{"runs":[{"id":123,"new":true}]}` means accepted for processing, not approved. Activate/publish the workflow for automatic intake. Open InvoiceIQ's **Automation inbox** → **Refresh**; locate the invoice, channel `n8n`, sender (unverified), decision and run ID. Open the run to inspect all eight stages.

The endpoint token permits intake only; it does not grant access to registry, approvals or the ledger. Email sender identity is unverified and must not be used to establish vendor identity or payment details.

For troubleshooting, 401 means check the matching token and Header Auth; 400 means inspect body, metadata and PDF; 429 means wait and retry with bounded backoff. A connection failure means verify the network, service name and port. If no trigger runs, confirm the mailbox, folder, attachments, workflow active state and new incoming mail. See the [detailed email integration documentation](EMAIL_AUTOMATION.md#connect-an-actual-mailbox-with-n8n) and [API reference](API.md).

### Communications queue

In **Automation inbox**, internal alerts and vendor clarification/acknowledgement drafts are recorded from applicable events. In a protected instance, switch to Manager, select **Review draft**, verify the intended recipient against trusted records, enter the reason and choose **Approve for manual sending**. Select **Export .eml** to download the draft. It will **not** send automatically. The notification bell provides in-app access to recent decisions and allows marking them read; it does not send external email.

## Analytics, reports and audit

| Page | How to use it |
|---|---|
| **Overview** | Inspect recorded activity (7/14/30 days), decision mix, PO utilization, recent runs and review queue. |
| **Financial impact** | Inspect approved value, exact duplicate face value, excess over PO balance, pending reviews, auto-approval rate and median engine latency. Follow run links for evidence. |
| **Risk radar** | Compare the recorded control outcomes and click a highlighted run/control to see the evidence. This is not a fraud probability model. |
| **Vendor intelligence** | Select a vendor to examine volumes, exception counts, approval outcomes and PO commitments. |
| **Anomaly intelligence** | Filter control exceptions or historical amount outliers; outliers need at least five prior approved same-vendor INR records and are informational. |
| **What-if simulator** | Enter hypothetical authorized/committed PO amounts, subtotal, tax, discount and total; adjust vendor/PO/duplicate/source switches, then run the simulation. It creates no invoice or write and does not exercise receipt controls. |
| **Invoice copilot** | Ask a read-only question about current invoice activity, exceptions or PO balances. The public instance uses deterministic ledger summaries; optional model synthesis requires protected configuration. Do not include confidential data. |
| **Audit history** | Search by invoice/vendor/PO, filter decision, sort by amount or recency, open a run and export CSV. |
| **Change history** | Inspect workflow decisions, corrections, assignments, policy/registry changes, actor, timestamp, reason and before/after details. |
| **Executive reports** | Use **Download PDF** for the current operational summary or **Download CSV** for run-level records. Reports reflect recorded data and are not accounting statements. |

Use **Search workspace** (Ctrl+K) to navigate to a page or locate a run. The sun/moon control switches theme. The notification bell opens recent notifications; **Guided demo** runs a real synthetic arithmetic exception, and **Demo mode** provides a fullscreen navigation walkthrough where supported.

**Interpretation:** flagged duplicate face value and excess PO billing are exposure indicators, not cash savings or actual money recovered; exposures may overlap. Never add overlapping metrics as a savings estimate.

## Evaluation and system health

- Open **Evaluation** to inspect the decision matrix, field-level exact matches, case results, local latency and one- vs two-worker throughput comparison. Use **Refresh metrics** to update recent processing, errors and current uptime.
- The bundled offline benchmark contains 42 synthetic initial decisions and 420 labelled field slots with AI disabled; it is not production or live-model accuracy. See [architecture/evaluation methodology](ARCHITECTURE.md#evaluation-and-reproducibility), [extended benchmark JSON](../results/benchmark_v2_results.json) and [original benchmark JSON](../results/benchmark_results.json).
- Open **System architecture**, choose an invoice run and select any pipeline stage to see the stage purpose and its recorded execution evidence.
- The [health endpoint](https://invoiceiq.tail8bd6ea.ts.net:10000/health) confirms current process health only; it does not establish external mailbox/AI readiness or continuous uptime.

## Troubleshooting and safety

| Symptom | Next step |
|---|---|
| Upload refused | Use a valid non-encrypted synthetic PDF of at most 2 MB on public instance. Check size and PDF structure. |
| Repeated sample rejected | Open the previous approved run and check exact or near-duplicate evidence. This is expected behavior on a shared ledger. |
| PO financial capacity exceeded | Inspect committed amounts and prior approval records; do not bypass validation. |
| Button unavailable / permission denied | Check the current persona and whether the action requires a protected deployment. Switch to Analyst for intake, Manager for final approval, Admin for allowed registry tasks. |
| Busy or rate-limited | Wait for processing to finish; public limits are 12 processing requests and 30 POST requests per minute across all visitors and a bounded ledger. If capacity is reached, use existing evidence or a separate local instance. |
| Service unavailable | Wait briefly and retry; check the health endpoint. Hosting must remain running. |
| AI or mailbox unavailable | Public mailbox and external AI are deliberately disabled. Use direct PDF processing or configure a protected instance following the technical guides. |

Public synthetic data are visible to other visitors. Never enter real supplier bank details, company confidential invoices, personal email, credentials or API keys. The sandbox does not execute payments, provide production identity assurance, send external email automatically, guarantee OCR accuracy or guarantee continuous service availability.

In a protected instance, Admin may use **Financial policy → Backup & recovery → Export database backup** to save a consistent SQLite snapshot. Store securely (not encrypted). Restore offline to a new path using [restore_backup.py](../src/restore_backup.py), as described in the [README](../README.md). Do not export or attempt to reset shared public data.

---

**Further reading:** [README](../README.md) · [Architecture and evaluation](ARCHITECTURE.md) · [Email automation](EMAIL_AUTOMATION.md) · [API reference](API.md) · [Sample inputs](../samples/).
