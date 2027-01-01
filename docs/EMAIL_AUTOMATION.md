# InvoiceIQ automation inbox

For a step-by-step walkthrough of the interface, role permissions, and public/protected deployment differences, see the [user guide — email automation and notifications](USER_GUIDE.md#email-automation-and-notifications).

The existing application accepts mailbox attachments through an intake-only HTTP API,
or accepts a saved RFC822 email (.eml) directly in Automation inbox. The latter is a
fully local demo, not a claim that a mailbox has been connected.

## Start and rehearse without external services

1. Run `python -m pip install -r requirements.txt` and restart `python src/app.py`.
2. In Automation inbox as Analyst, upload `samples/example-invoice.eml`.
   A real PDF is extracted from the email and processed using the normal pipeline.
3. Refresh Automation inbox after the run completes. The internal decision alert and
   vendor acknowledgement draft appear. Reuploading the exact same message/attachment
   returns the original run identifier, not a new financial commitment.
4. Switch to Manager. Review the draft, verify the sender independently and enter a
   reason. Download the approved .eml for manual sending. No email is sent by the app.
5. Switch to Admin and download the procurement CSV template. Change sample IDs if
   needed, select the file and preview it. Commit only after validating the preview.
   XLSX may use the same columns on its active sheet, with no formulas.

## Connect an actual mailbox with n8n

Use a dedicated synthetic-test mailbox and folder. Never use a personal inbox or
real financial data for the shared prototype. Configure a randomly generated,
at least 32-character `INVOICEIQ_INGEST_TOKEN` in the InvoiceIQ server environment
and a Header Auth credential in n8n (header name Authorization, value Bearer
followed by the same token). Keep the secret out of code, URLs and workflow exports.

1. Create an Email Trigger (IMAP) or Gmail trigger in n8n, with the dedicated
   mailbox credentials. Enable attachment retrieval and configure a test folder.
2. Split attachments into individual items. Filter to PDF attachments only.
   Preserve the sender's single email address, provider message ID and filename
   for each item. Ensure that retrying the same attachment preserves its ID.
3. Add an HTTP Request node:
   - Method POST; URL `https://YOUR-INVOICEIQ-HOST/api/integration/email`.
     When n8n runs in Docker on the same Windows computer, configure the host
     networking appropriately; an n8n container's localhost is not the app's host.
   - Authentication: the Header Auth credential from above.
   - Headers: Content-Type = application/pdf; X-Sender = sender email (not display
     name); X-Message-ID = stable provider message ID; X-Filename = URL-encoded name.
   - Send body using the attachment binary property (n8n binary file body).
4. Test with a synthetic attachment. A successful HTTP 202 contains
   `{"runs":[{"id":123,"new":true}]}`; a replay returns `new:false`.
   Use the id to inspect the run in InvoiceIQ. HTTP 429 requires bounded retries
   with backoff; HTTP 400 or 401 requires correction, not repeated retries.
5. Activate the workflow only after checking a test run. Keep outbound SMTP disabled
   in the demonstration; managers export approved drafts for manual transmission.

The inbound API is intentionally scoped: the bearer token cannot access registry,
approvals, documents or dashboards. It is disabled until a token is configured.
Email identities are not authenticated by InvoiceIQ and must not establish vendor
identity or payment details. The PDF invoice still goes through every financial
control. The repository includes an [importable inactive n8n workflow template](../automation/n8n-invoiceiq-workflow.json), not mailbox credentials. Activation and secret configuration happen in a protected deployment.

## Spreadsheet limits

UTF-8 CSV or XLSX, 2 MB compressed maximum, 500 rows, active XLSX sheet only.
Exact column headings: kind,id,name,status,vendor_id,amount,description,currency.
Use vendor or po as kind, Approved or Blocked as vendor status, INR as PO
currency, and amounts in rupees (up to two decimal places). Vendors are processed
first. Preview rolls back; commit revalidates all rows and is atomic. Existing IDs
are rejected, rather than replacing purchase orders or financial commitments.

## Notification behavior

Internal decision and SLA notifications are persisted in the workspace automatically;
the service checks for later status/escalation changes every 10 seconds. Receipt
and clarification drafts are manager-gated for manual export. It does not
automatically send email, verify mailbox identity, or guarantee notification delivery.
A protected deployment requires reliable hosting and durable data storage.
