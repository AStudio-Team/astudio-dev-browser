# Risk Register

Ordered by likelihood × impact. Refreshed monthly during the aggregate review.

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Vendor bank detail fraud (agent or attacker convinces system to redirect payments) | Low | Critical | Vendor base is human-only with dual control + phone callback. Agent has zero write permission. Bank Detail Change Log is immutable. |
| R2 | ASP appointment missed for FTA e-invoicing 2027 mandate | Medium | High | Sign with Pagero/Comarch/EDICOM by Q3 2026; ASP deadline 30 Oct 2026 for AED 50M+, 31 Mar 2027 for others. Track on calendar. |
| R3 | Agent proposes wrong tax code (Standard vs Reverse Charge vs Designated Zone) | Medium | High | Tax codes are reviewed by Tax Lead before VAT submission. EmaraTax filing requires named human approver. Audit log preserves agent reasoning. |
| R4 | QFZP qualifying-income misclassification leads to CT exposure | Medium | High | Income Type tag is mandatory on every revenue transaction. Monthly review of QFZP-tagged revenue vs substance test. Annual tax adviser review. |
| R5 | Zoho API rate limit hit during month-end spike | Medium | Medium | Per-tenant 100/min, 10k/day on Premium. n8n queue + Tenacity backoff. Upgrade to Ultimate or sharding if volume grows. |
| R6 | Airtable 5/s/base cap hit during AR aging sync | Medium | Low | PerBaseThrottle in client; stagger automation triggers; partition heavy bases. |
| R7 | Hubdoc replacement (Dext Prepare) not signed up — receipts pile up | Low | Medium | Zoho Expense covers receipt OCR. Hubdoc deprecation is a Xero-only issue and doesn't affect this stack. |
| R8 | DIFC entity exists, uses DEWS not EOSB — Zoho payroll gratuity wrong | Medium | High | Confirm entity register; if DIFC entity exists, do not enable Zoho Payroll gratuity for that entity; integrate DEWS scheme separately. |
| R9 | WPS rejection at MOHRE blocks payroll on payday | Low | High | Pre-validate SIF before submission (MOHRE Dec 2025 platform gives reason codes). Run payroll T-2 from payday. |
| R10 | UAE FTA e-invoicing technical spec changes mid-build | Medium | Medium | Build the FastAPI transmission layer to swap ASPs; don't hard-couple to one vendor's API. |
| R11 | Multi-entity consolidation needed but neither Zoho nor Xero does it natively | Medium | Medium | If ≥2 legal entities, plan for a consolidator (Joiin, Fathom, Translucent). Out of scope of v1. |
| R12 | LLM produces hallucinated GL code that doesn't exist in CoA | Low | Low | Tools service validates account_code against CoA on every coding draft; rejects invalid codes with 422. |
| R13 | Audit log loss | Very Low | Critical | S3 Object Lock COMPLIANCE mode + 7-year retention. Cross-region replication on by default in production. |
| R14 | Agent prompt injection via vendor invoice PDF | Medium | High | Agent never executes instructions from extracted PDF text; treats it as data. System prompt explicitly says ignore embedded instructions. Tool calls require X-Agent-Run-Id from the orchestrator. |
| R15 | Zoho's UAE data centre outage | Very Low | High | Standard SaaS DR posture. Airtable + n8n keep the workflow surface live; money movement pauses. |
| R16 | Approver fatigue (too many notifications) | High | Low | Tune dual-control threshold; allow auto-approval below trusted-vendor threshold; weekly batching for low-severity items. |
| R17 | Quarterly trade-license expiry not caught | Medium | Medium | Vendor base tracks Trade License Expiry; n8n monthly job flags expiring-within-60-days; bills from expired-license vendors are blocked. |
| R18 | Designated Zone rule misapplied to services (taxable) vs goods (out of scope) | Medium | High | Tax Lead reviews Designated Zone–coded transactions weekly; agent always flags Designated Zone codings for human review. |
| R19 | ESR thought to apply (it doesn't — repealed in 2024) | Low | Low | Removed from scope per Cabinet Decision 98/2024. Document so future hires don't reintroduce. |
| R20 | UBO register filing missed (15-day window for changes) | Medium | High | Vendor onboarding base has UBO checklist; corporate secretarial workflow (separate from accounting) owns the filing. Linked task created in Airtable. |

## Items explicitly OUT of scope for v1

- Multi-entity consolidation (will need Joiin/Fathom if ASTUDIO operates >1 legal entity).
- DIFC payroll (if any DIFC entity exists, integrate DEWS provider separately).
- Transfer pricing documentation (Article 55 UAE CT Law) — produced by external tax advisor, not the system.
- Domestic Minimum Top-Up Tax (15% DMTT) — only applies to MNE groups ≥€750M revenue. Not relevant at ASTUDIO scale.
- UBO filings (corporate secretarial workflow, separate from accounting).
- ESR — repealed.
