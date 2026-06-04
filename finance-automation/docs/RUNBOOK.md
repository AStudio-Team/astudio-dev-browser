# Runbook — ASTUDIO Finance Automation

## Day-1 setup checklist

### Prerequisites
- [ ] Zoho One subscription, UAE data centre selected (Abu Dhabi or Dubai)
- [ ] Zoho Books Elite or Ultimate (Elite minimum — required for multi-currency)
- [ ] Zoho Payroll enabled, MOHRE Establishment ID loaded, WPS bank routing configured
- [ ] Airtable Business plan (5+ finance seats)
- [ ] AWS account with S3 access in `me-central-1`
- [ ] Anthropic API key
- [ ] n8n instance (self-hosted on a small VPS recommended)
- [ ] Slack workspace with `#finance-close`, `#finance-escalations` channels

### Zoho setup
1. **Import CoA** — `coa/zoho_books_coa.csv` via Settings → Chart of Accounts → Import.
2. **Tracking categories** — create 5 categories from `coa/tracking_categories.csv` under Settings → Tracking Categories. Mark Entity, Income Type, Department, VAT Zone as mandatory on transactions.
3. **Bank feeds** — connect FAB, ENBD, ADCB, Mashreq, Wio via Banking → Add Bank Account → Live Feed.
4. **VAT** — Settings → Taxes → VAT → register UAE VAT, set 5% standard, configure Designated Zone toggle if applicable. Connect EmaraTax under Integrations.
5. **CT** — Settings → Taxes → Corporate Tax → register, set financial year, enable QFZP tagging on income tracking category.
6. **OAuth app** — Zoho Developer Console → create Self-Client app, scopes: `ZohoBooks.fullaccess.all`. Save Client ID, Client Secret, generate Refresh Token.
7. **Webhooks** — Settings → Automation → Workflow Rules → create rules for `Bill.Created`, `Bill.Updated`, `Invoice.Created`, `Invoice.PaymentReceived` → POST to n8n endpoints.

### Airtable setup
```bash
# Bootstrap creates the 6 bases from the JSON schemas.
cd finance-automation/airtable
python bootstrap.py --airtable-api-key $AIRTABLE_API_KEY --workspace-id wspXXXX
```
Then in each base: build Interfaces per the `interfaces` section of each schema JSON. Add Slack and email integrations in Automations.

### n8n setup
1. Import each workflow in `n8n/workflows/*.json` (Workflows → Import from File).
2. Set environment variables: `ZOHO_ORG_ID`, `AIRTABLE_BASE_AP`, `AIRTABLE_BASE_AR`, `AIRTABLE_BASE_EXPENSE`, `AIRTABLE_BASE_VENDOR`, `AIRTABLE_BASE_CLOSE`, `AIRTABLE_BASE_EXCEPTION`, `TOOLS_URL`, `TOOLS_API_TOKEN`, `AGENT_RUNNER_URL`.
3. Configure Zoho OAuth2 credential under Credentials.
4. Activate workflows after smoke testing.

### Typed-tool service deployment
```bash
cd finance-automation/tools
cp .env.example .env
# Fill in real values
docker build -t astudio-finance-tools .
docker run --env-file .env -p 8080:8080 astudio-finance-tools
# Or deploy to Cloud Run / Fly / Railway / a VPS
```
Test:
```bash
curl -H "X-API-Token: $API_TOKEN" -H "X-Caller: smoke" http://localhost:8080/healthz
curl -H "X-API-Token: $API_TOKEN" -H "X-Caller: smoke" http://localhost:8080/v1/aging
```

### Audit log bucket
```bash
aws s3 mb s3://astudio-finance-audit --region me-central-1
aws s3api put-object-lock-configuration --bucket astudio-finance-audit \
  --object-lock-configuration '{"ObjectLockEnabled":"Enabled","Rule":{"DefaultRetention":{"Mode":"COMPLIANCE","Years":7}}}'
```

## Day-to-day operations

### Daily approval queue (5–10 min)
- Open Airtable AP Approval Queue Interface.
- Review pending bills sorted by aging, oldest first.
- Approve / reject / send-back. L1 acts first; system routes L2 only when threshold crossed.

### Weekly review (15–20 min)
- Open Airtable Exception Log → Daily Triage Queue.
- Resolve open exceptions. Identify any patterns worth proposing as a policy change.

### Month-end (target: 1 day)
1. Workflow 04 runs at 04:00 UTC on day 1, creates the punch list, kicks off agent drafts.
2. By 08:00 GST, the agent has populated draft journals for accruals, deferred revenue, FX revaluation, and depreciation.
3. Finance lead opens the Month-End Punch List, walks each task in order, approves or amends each draft.
4. Sign-off task is gated on no open critical exceptions.
5. VAT return submitted via Zoho's direct EmaraTax filing after Tax Lead sign-off.

### Monthly aggregate review (your original "monthly approval")
- Open Airtable Exception Log → Monthly Performance Dashboard.
- Review: total exceptions, auto-resolution rate, average time to resolve, agent token cost, hours saved vs baseline, proposed policy changes.
- Approve or adjust policy thresholds (in env vars on the tools service, then restart).

## Incident playbook

| Symptom | Cause | Fix |
|---|---|---|
| Zoho 429 errors in n8n logs | Per-minute or daily API cap hit | n8n auto-backs-off (Tenacity retry); if persistent, raise cap (Premium → Ultimate) or split into separate org IDs |
| Airtable 429 | 5/s/base cap | PerBaseThrottle in `airtable.py` handles this; if it's the dunning workflow at 09:00, stagger automation triggers |
| Agent proposes coding with 0% confidence | Vendor has no history | Treat the bill as "first invoice from new supplier", confirm against PO and contract, code it manually; next time vendor history will inform agent |
| Bank rec shows lots of unmatched lines | Bank feed gap day | Use CSV import as fallback; check Zoho's bank feed status dashboard |
| EmaraTax filing failed | Zoho ↔ EmaraTax token expired | Re-authorize under Settings → Integrations → EmaraTax |
| Vendor sanctions hit | New vendor on screening | Block in Airtable, do not pay, document decision in Bank Detail Change Log |
| Agent raised >5 critical exceptions in a day | Pattern shift (new vendor type, new project type, currency change) | Pause autonomous coding (env var `AGENT_PROPOSE_ONLY=true`), let humans code for 5 days, then re-enable |
| WPS rejected at MOHRE | SIF amount differs from filed contract | Use the rejection reason from the Dec 2025 MOHRE platform; fix in Zoho Payroll employee record, re-run |

## Shadow mode (first 60 days)

Run the system in parallel without authority to post to Zoho:
- Set env var `AGENT_PROPOSE_ONLY=true` on the tools service.
- All `/v1/bills/pay`, `/v1/invoices/create`, `/v1/vat/submit` calls return `dry_run` and persist the would-be payload to Airtable Exception Log with severity = info.
- Daily diff: compare what the agent proposed vs what humans actually did.
- Target before going live: <2% mismatch on AP coding, <5% on bank rec proposals, 0 mismatches on payroll.

## Disaster recovery

- **Zoho outage** — Airtable remains functional as the workflow surface. n8n queues retries on Zoho calls. No money moves until Zoho is back.
- **Airtable outage** — Zoho retains source of truth. n8n queues `Mirror to Airtable` calls. No data is lost.
- **n8n outage** — webhooks retry from Zoho; restart n8n; missed events back-filled by the hourly aging sync.
- **Tool service outage** — money-moving paths fail closed (humans cannot push payments through automation). Manual Zoho UI remains as the fallback.

## Cost monitoring

- Anthropic dashboard: alert at $400/mo spend.
- Zoho API quota: monitored in Zoho Books → Settings → API Usage.
- Airtable: monitor automation runs near 100k/month on Business plan.
- AWS: S3 Object Lock costs are negligible at ASTUDIO's expected volume.
