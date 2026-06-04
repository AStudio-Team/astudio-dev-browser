# ASTUDIO Finance Automation

End-to-end finance automation for ASTUDIO (UAE creative/dev agency) — Zoho Books as the system of record, Airtable as the workflow surface, n8n in between, a typed-tool FastAPI service enforcing policy on every money-moving action, and Claude as the agent. Target: 3-day monthly close → 1-day close across AP / AR / Payroll / Reconciliation / Tax.

## Why this stack

Verified against UAE-specific requirements in June 2026 by three research agents (two scrapers + one verifier). Key drivers:

- **Zoho Books is an FTA Digital Tax Integrator** — direct EmaraTax VAT filing. Xero generates a return for manual upload.
- **Zoho has live UAE data centres** in Abu Dhabi and Dubai (since 2024–25). Xero data is offshore.
- **Native UAE payroll, WPS SIF generation, EOSB** in Zoho Payroll. Xero has no native UAE payroll.
- **Direct UAE bank feeds** (FAB, ENBD, ADCB, Mashreq, Wio) on Zoho. Xero gap on FAB at least.
- **Zoho Books MCP server** launched 2026 with ~708 Finance MCP tools. Xero MCP exists too but Zoho is deeper for the agent layer.
- **E-invoicing**: neither Zoho nor Xero is on the MoF Pre-Approved ASP list — both require a separate ASP (Pagero, Comarch, EDICOM, Cygnet) for Peppol PINT-AE transmission. Tied.

See `docs/ARCHITECTURE.md` for the full system and `docs/RISKS.md` for the risk register.

## Repository layout

```
finance-automation/
├── README.md                         # this file
├── coa/
│   ├── zoho_books_coa.csv            # importable UAE creative-agency chart of accounts
│   └── tracking_categories.csv       # Entity / Income Type / Department / VAT Zone / Project / Client
├── airtable/
│   ├── schemas/                      # 6 base schemas as JSON
│   │   ├── 01_ap_approval_queue.json
│   │   ├── 02_ar_pipeline.json
│   │   ├── 03_expense_triage.json
│   │   ├── 04_vendor_onboarding.json
│   │   ├── 05_month_end_punch_list.json
│   │   └── 06_exception_log.json
│   └── bootstrap.py                  # creates the 6 bases via Airtable Meta API
├── tools/                            # FastAPI typed-tool service
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── .env.example
│   ├── app/
│   │   ├── main.py                   # endpoints
│   │   ├── models.py                 # Pydantic schemas
│   │   ├── policy.py                 # enforcement (sanctions, KYC, caps, dual control, SoD)
│   │   ├── audit.py                  # S3 Object Lock writer
│   │   ├── zoho.py                   # Zoho Books REST client (no official SDK exists)
│   │   ├── airtable.py               # Airtable client with per-base throttle
│   │   └── config.py                 # env settings
│   └── tests/
│       └── test_policy.py            # 9 tests — all pass — verifies safety logic
├── n8n/workflows/
│   ├── 01_zoho_bill_to_airtable.json
│   ├── 02_airtable_approval_to_zoho_payment.json
│   ├── 03_milestone_to_draft_invoice.json
│   ├── 04_monthly_close_orchestrator.json
│   └── 05_ar_aging_dunning.json
├── agents/
│   ├── claude_finance_agent.md       # system prompt
│   └── mcp_config.json               # MCP servers for Zoho, Airtable, typed tools
└── docs/
    ├── ARCHITECTURE.md
    ├── RUNBOOK.md                    # setup + day-to-day ops + incident playbook
    └── RISKS.md                      # 20-item risk register
```

## Quick start

```bash
# Run the policy tests (no external deps required)
cd tools
python -m venv .venv && .venv/bin/pip install pydantic pytest
.venv/bin/python -m pytest tests/test_policy.py -v
# → 9 passed

# Bootstrap Airtable bases
cd ../airtable
python bootstrap.py --airtable-api-key $AIRTABLE_API_KEY --workspace-id wspXXXX

# Run the tools service locally
cd ../tools
cp .env.example .env  # fill in
uvicorn app.main:app --reload --port 8080
```

Production deployment: see `docs/RUNBOOK.md`.

## What this gets you on day 1

- Chart of accounts ready to import.
- Six Airtable bases ready to bootstrap.
- A FastAPI service that mediates every money-moving action with a tested policy engine (sanctions / KYC / hard cap / daily cap / dual control / segregation of duties / idempotency / immutable audit log).
- Five n8n workflows wiring Zoho ↔ Airtable bidirectionally with rate-limit-aware throttling.
- A Claude system prompt + MCP config for the finance agent.
- A runbook for setup, day-to-day operations, and incidents.
- A 20-item risk register reviewed monthly.

## What still needs ASTUDIO-specific input before going live

These can't be sourced from public research:

1. **Final CoA review** — confirm or amend the proposed account list against current Xero/Zoho export.
2. **Bank account allocation** — which banks does ASTUDIO actually use? (CoA assumes ENBD, ADCB, FAB, Wio — adjust if different.)
3. **Entity structure** — mainland LLC, free-zone names, DIFC presence (affects gratuity scheme).
4. **Headcount + payroll cycle dates** — for Zoho Payroll setup.
5. **CT election** — QFZP or Small Business Relief.
6. **Trusted-vendor allowlist** — vendors that can be paid below the dual-control threshold without a second approver.
7. **Approver register** — who are the L1 and L2 approvers per category.
8. **Slack channel IDs** for notifications.

## Compliance posture

| Area | Status |
|---|---|
| FTA VAT 5% | Zoho Books submits directly to EmaraTax (Digital Tax Integrator). |
| FTA Corporate Tax 9% | Tracking categories support QFZP / Mainland / SBR classification. Quarterly review process owned by Tax Lead. |
| FTA E-Invoicing (PINT-AE Peppol) | External ASP integration required by 30 Oct 2026 (large taxpayers) or 31 Mar 2027 (others). ASP contract is a separate procurement line item. |
| WPS (MOHRE) | Zoho Payroll auto-generates SIF; integrates with Dec 2025 MOHRE upgraded platform. |
| EOSB | Calculated by Zoho Payroll for mainland and standard free zones. DIFC entities use DEWS (separate). |
| ESR | Repealed (Cabinet Decision 98/2024). Out of scope. |
| UBO | Out of accounting scope. Vendor base tracks UBO disclosure; filings owned by corporate secretarial. |
| Data residency | Zoho UAE data centres (Abu Dhabi, Dubai). Audit log in AWS me-central-1. |
| Audit trail | Every tool call → S3 Object Lock COMPLIANCE mode, 7-year retention. |
