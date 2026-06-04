# ASTUDIO Finance Automation — Architecture

## Goal

Drop monthly accounting cycle time from **3 days to 1 day** while improving auditability and reducing money-movement risk.

## Stack at a glance

| Layer | Component | Role |
|---|---|---|
| System of record | **Zoho Books** (UAE region, Elite/Ultimate) | Ledger, AR, AP, banking, multi-currency, tax. Direct EmaraTax VAT filing. Native WPS + EOSB via Zoho Payroll. |
| Workflow surface | **Airtable** — 6 bases | Pre-ledger approvals, milestone tracking, dunning, vendor KYC, month-end punch list, exception log. |
| Integration layer | **n8n** (self-hosted) | Rate-limited queue between Zoho ↔ Airtable. Handles idempotency, retries, echo-loop suppression. |
| Policy + audit | **FastAPI typed-tool service** (Python) | Wraps all money-moving Zoho writes. Enforces caps, dual control, sanctions, KYC, segregation of duties. Writes immutable audit log to S3 Object Lock. |
| Intelligence | **Claude Sonnet 4.6** (Opus 4.7 for month-end) | Drafts bill coding, journals, dunning emails, anomaly review. Always proposes; never disposes. Wired via Zoho Books MCP + Airtable MCP + the typed-tool service. |
| Compliance transmission | **External MoF-approved ASP** (Pagero / Comarch / EDICOM / Cygnet) | Peppol PINT-AE transmission for FTA e-invoicing 2026/27 mandate. Neither Zoho nor Xero is on the ASP list. |

## Data flow — happy path for a vendor bill

```
Vendor email → Zoho Expense OCR → Zoho Books (Bill created)
                                       │
                                       │ webhook
                                       ▼
                       n8n workflow 01 (idempotent mirror)
                                       │
                                       ▼
                       Airtable AP Approval Queue (record created, status "Pending Coding Review")
                                       │
                                       │ kicks off
                                       ▼
                       Agent (Claude Sonnet 4.6) via MCP + typed tools
                       — pulls vendor history from Zoho
                       — proposes GL code, project, department, VAT treatment
                       — POST /v1/bills/persist-draft (status → "Pending Approval L1")
                                       │
                                       ▼
                       Human L1 in Slack/Airtable Interface — approve or reject
                       (auto-flagged for L2 dual control if > AED 10,000 or new vendor)
                                       │
                                       │ status → "Approved - Awaiting Payment"
                                       ▼
                       n8n workflow 02 → POST /v1/bills/pay
                                       │
                                       ▼
                       PolicyEngine checks: KYC age, sanctions, hard cap, daily cap, dual control, SoD
                                       │
                                       ▼
                       Zoho vendorpayments POST → audit log → Airtable status "Paid"
```

## Hard rules enforced in code

- **Vendor bank detail changes** — completely outside the agent's permission. Human-only, dual control, phone-callback verification.
- **Pay-bill hard cap** — AED 25,000 per transaction (configurable but never overridable by agent).
- **Daily payment cap** — AED 100,000 (configurable).
- **Dual control threshold** — AED 10,000. L1 + L2 must be different humans (segregation of duties).
- **New vendor window** — 30 days minimum from onboarding before any automated payment.
- **Sanctions block** — any vendor with status "Blocked" cannot receive payment regardless of approvals.
- **VAT/CT filing** — must include a named human approver in the request body.
- **Idempotency keys** — every money-moving request requires one; duplicate keys are rejected.
- **Audit log** — every (caller, tool, request, result, status) tuple → S3 Object Lock, 7-year retention.

## Where AI agents help and where they don't

| Function | Agent role | Human role |
|---|---|---|
| Bill OCR + extraction | Zoho Expense OCR | None |
| Bill GL coding | Propose code + project + VAT | Approve / override |
| Bank reconciliation matching | Propose matches | One-click confirm |
| Month-end accruals | Draft balanced journals | Review + approve |
| FX revaluation | Pull rates + draft journal | Approve |
| Deferred revenue release | Compute per retainer schedule | Approve |
| Dunning emails | Draft + tone-adapt | Send (initially); auto-send after 60 days clean |
| Anomaly detection | Flag variances, duplicates, round-trips | Investigate |
| Variance commentary | Draft month-over-month explanation | Edit |
| Payroll run | None | All human via Zoho Payroll UI |
| Vendor onboarding | None | All human |
| VAT/CT filing | Pre-review tax-code coverage | Sign + submit |
| Vendor bank changes | None | Dual control with callback |

## Tiering of action by reversibility

- **Auto-execute** — reads, drafts, mirrors. Cheap to undo.
- **Same-day approval** — bill coding, draft invoices, draft journals, dunning emails. Reviewable in <2 minutes per item.
- **Dual-control approval** — payments > AED 10k, vendor onboarding, vendor bank changes, journals > AED 50k. Two humans, different individuals.
- **Monthly aggregate review** — agent performance, exception rates, cost, policy threshold proposals. This is the only thing actually reviewed monthly (per the original goal); money-moving actions are always reviewed sooner.

## What "1 day" means in practice

A breakdown of the projected 7-hour close, after the system is live and trusted:

| Task | Time |
|---|---|
| Bank reconciliation (review agent matches) | 1 hr |
| AP / AR cut-off review | 1 hr |
| Approve agent-drafted accrual / FX / deferred revenue / depreciation journals | 1.5 hr |
| Payroll review and approval | 1 hr |
| VAT 201 review and submit to EmaraTax | 1 hr |
| Variance commentary review + management pack | 1 hr |
| Final sign-off | 0.5 hr |

The remaining time savings come from the fact that AP coding, expense triage, invoice issuance, and AR follow-up happen *during the month* via the agent, instead of being batched at close.
