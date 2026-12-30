# Five-minute InvoiceIQ demo
Use the deployed URL with the demo gateway credentials supplied separately. Use only synthetic samples. A fresh ledger is preferred: existing invoices may trigger legitimate duplicate controls. Do not reset a shared ledger without permission.

| Time | Screen | Action and narration |
|---|---|---|
| 0:00–0:35 | Overview | Explain AP problem, approval vs payment readiness, and the evidence-first design. |
| 0:35–1:20 | Intake / sample | Process Standard invoice as analyst. Open the run, compare extracted evidence on the PDF, inspect vendor, PO, arithmetic and remaining balance. A clean low-value result can auto-approve. |
| 1:20–1:55 | Intake | Process Resubmitted invoice. Exact duplicate is blocked and does not add a commitment. Demonstrate near-duplicate sample if clean ledger allows; explain that similarity is a review signal. |
| 1:55–2:40 | Lifecycle / approvals | Process missing-PO sample. Examine candidate PO and evidence; correct or confirm with note. Explain required manager sign-off. Assign the reviewer as manager. Show staged approval and audit trail. |
| 2:40–3:20 | Procurement / policy | Show vendor, PO and remaining commitment; explain receipt-controlled PO. As admin inspect configurable thresholds and version history without editing live policy. |
| 3:20–4:20 | Evaluation | Point out 42/42 decisions, 420/420 slots, 0/32 false approvals and confusion matrix. AI disabled, local Windows benchmark, synthetic only. Explain the measured 1- vs 2-worker batch and live monitor scope. |
| 4:20–5:00 | Payment readiness / wrap | Show the approved handoff queue and the audit log. No actual payment. Mention optional named login, free storage limitation, manual backup, and independent real-invoice validation as next steps. |

Optional: If live AI-assisted extraction is configured and demonstrably working, process its unstructured fixture and explain why fields require verification. If the provider fails, disclose the fallback instead of claiming model success.

Record a five-minute screen capture using the exact live site and the steps above. Keep real login details, API keys, and other browser tabs out of the recording. No recording is bundled with the source.
