# Five-minute case study demo — InvoiceIQ

**Goal:** demonstrate an invoice-to-decision process, not a slide deck. Use a fresh demo database and synthetic PDFs. Rehearse on the exact deployed URL before recording; verify sample uploads, reviewer actions, and API/OCR availability first.

| Time | Screen / action | Narration |
|---|---|---|
| 0:00–0:25 | Overview, then procurement registry | “Accounts payable teams spend time extracting, checking and matching invoices against purchasing records. InvoiceIQ automates the safe portion and surfaces exceptions with evidence, rather than blindly approving transactions.” |
| 0:25–1:10 | Process **Standard invoice**, inspect output and evidence | “This is a real PDF, not a mocked run. The service extracts fields, checks arithmetic, validates the vendor, matches the PO, and checks duplicate and remaining balance controls. A passing invoice creates a commitment, not a payment. Each event and its source evidence is persisted.” |
| 1:10–1:40 | Process **Resubmitted invoice** | “The underlying document content differs, but the vendor and invoice number match a previously approved invoice. It is rejected with a reference to the original decision, and no additional commitment is created.” |
| 1:40–2:30 | Process **Maintenance instalment 1**, **Maintenance instalment 2**; open balance view | “A PO may cover multiple invoices. The first two legitimate instalments consume INR 59,000 and INR 35,400 against a 100,000 PO. The remaining balance is INR 5,600. A transaction serializes balance and duplicate checks, including concurrent uploads.” |
| 2:30–3:00 | Process **Excess instalment** | “This invoice passes arithmetic, but it exceeds the remaining authorized commitment. It is routed to review with the exact financial difference, rather than automatically paid.” |
| 3:00–3:45 | Process **Image-only scanned invoice** | “A scanned invoice has no usable native text. The OCR path reads the rendered document; a missing purchase-order reference cannot be safely guessed. The system ranks plausible candidates based on vendor, currency, remaining balance and description evidence. A reviewer may confirm a candidate, which rechecks the current financial controls.” If OCR is unavailable, disclose that and use the missing-reference PDF to demonstrate the same reviewer workflow. |
| 3:45–4:20 | Confirm one candidate with a note, inspect decision/audit trail | “The reviewer provides a named decision and justification. The system does not bypass remaining controls: it checks vendor, duplicate, and current PO balance again before committing.” |
| 4:20–4:45 | Evaluation tab | “The reproducible offline synthetic benchmark contains 36 runs across three layouts, itemized invoices, stateful instalments, duplicates and one scan. All 36 outcomes were correct with zero false approvals; 300 labelled fields were correct. These are test-dataset results, not real-world accuracy claims.” |
| 4:45–5:00 | Overview | “The design separates document intelligence from financial policy. Next steps are more real-world formats, production identity controls, integration with ERP and better extraction across complex tables. No actual payment is initiated.” |

## Optional AI-specific demo variation

If the API key is configured and the live model test passes, briefly use **Unstructured invoice (AI-assisted)** in place of the standard invoice's extended evidence walkthrough. This sample deliberately uses narrative text instead of field labels. The model supplies fields with exact source excerpts. Because AI-derived fields are untrusted until verified, the decision goes to review; verified evidence is eligible for a fresh policy check. Do not claim API performance if the key/provider failed. The original benchmark is local offline extraction and OCR only.

## Interview talking points

- **Why a hybrid?** Generative extraction is probabilistic; invoice settlement and approved PO balances are exact policy constraints. Keep the model out of authorization.
- **Why SQLite?** One service and durable transactions fit a short local prototype. Production would move to a managed relational database with proper identity, role controls and ERP integrations.
- **Concurrency:** approval writes run and balance commitment in a serialized SQLite transaction. Retried or concurrent duplicate submissions cannot create duplicate commitments.
- **PO matching:** exact reference has priority; missing references are candidate-ranked but never guessed. Reviewer selection is checked against current policy and available balance.
- **Limits:** invoices are synthetic; OCR and LLM results can be imperfect; current item extraction targets supported tabular labels and does not cover every complex vendor format. An AP team would define tolerance, tax, three-way matching and vendor bank-account controls before production rollout.
