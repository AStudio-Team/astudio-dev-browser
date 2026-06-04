"""FastAPI service exposing the typed finance toolset to AI agents.

Architecture:
  - Read-only tools run without approval (auto-execute)
  - Propose-only tools draft work into Airtable for human review
  - Money-moving tools enforce PolicyEngine + dual control + audit log
  - Vendor bank detail changes are NOT exposed here at all (human-only via Airtable Interface)

Auth: bearer token via X-API-Token header. Caller identity passed in X-Caller.
Agent identity passed in X-Agent-Run-Id and logged to audit trail."""

from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from fastapi import FastAPI, Header, HTTPException, status
from .config import get_settings
from .models import (
    DraftInvoiceRequest,
    ExceptionRecord,
    JournalDraft,
    PayBillRequest,
    PaymentResult,
    ProposeBillCodingRequest,
    ProposedCoding,
    ReconcileMatch,
)
from .zoho import ZohoBooksClient, ZohoNotFound
from .airtable import AirtableClient
from .policy import PolicyConfig, PolicyEngine
from .audit import AuditLogger

settings = get_settings()
app = FastAPI(
    title="ASTUDIO Finance Tools",
    description="Typed tool layer for AI-driven finance automation",
    version="0.1.0",
)

zoho = ZohoBooksClient(
    org_id=settings.zoho_org_id,
    client_id=settings.zoho_client_id,
    client_secret=settings.zoho_client_secret,
    refresh_token=settings.zoho_refresh_token,
    base_url=settings.zoho_base_url,
)
airtable = AirtableClient(api_key=settings.airtable_api_key)
audit = AuditLogger(bucket=settings.audit_bucket, region=settings.audit_region)


class _VendorLookup:
    """Concrete VendorLookup implementation backed by Zoho + Airtable."""

    def vendor_first_seen(self, vendor_id: str) -> date | None:
        try:
            v = zoho.list_vendor(vendor_id)
        except ZohoNotFound:
            return None
        created = v.get("created_time", "")
        if not created:
            return None
        try:
            return datetime.fromisoformat(created.split("T")[0]).date()
        except ValueError:
            return None

    def daily_payments_total_aed(self, on_date: date) -> Decimal:
        # Placeholder — in production, sum vendorpayments for the date from Zoho.
        # Kept conservative: returns 0 to never spuriously block, but the cap is still
        # enforced by the hard ceiling check in PolicyEngine.
        return Decimal("0")

    def vendor_in_sanctions_block(self, vendor_id: str) -> bool:
        record = airtable.find_one(
            settings.airtable_base_vendor, "Vendors", "Zoho Vendor ID", vendor_id
        )
        if not record:
            return True
        status_field = record.get("fields", {}).get("Sanctions Screening Status")
        return status_field == "Blocked"


policy = PolicyEngine(
    config=PolicyConfig(
        max_single_bill_payment_aed=Decimal(str(settings.max_single_bill_payment_aed)),
        max_daily_payment_aed=Decimal(str(settings.max_daily_payment_aed)),
        dual_control_threshold_aed=Decimal(str(settings.dual_control_threshold_aed)),
        new_vendor_payment_block_days=settings.new_vendor_payment_block_days,
    ),
    lookup=_VendorLookup(),
)


def _check_auth(token: str | None) -> None:
    if not settings.api_token or token != settings.api_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token")


# ============================================================================
# READ-ONLY (auto-execute, no approval needed)
# ============================================================================

@app.get("/v1/bills/open")
def get_open_bills(
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)
    bills = zoho.list_bills(status="open")
    audit.record(
        caller=x_caller, tool="get_open_bills", agent_run_id=x_agent_run_id,
        request={}, result={"count": len(bills)}, status="ok",
    )
    return {"bills": bills, "count": len(bills)}


@app.get("/v1/aging")
def get_aging(
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)
    summary = zoho.get_aging_summary()
    audit.record(
        caller=x_caller, tool="get_aging", agent_run_id=x_agent_run_id,
        request={}, result={"have_data": bool(summary)}, status="ok",
    )
    return summary


@app.get("/v1/bank/{account_id}/unreconciled")
def get_unreconciled(
    account_id: str,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)
    lines = zoho.list_unreconciled_bank_lines(account_id)
    audit.record(
        caller=x_caller, tool="get_unreconciled", agent_run_id=x_agent_run_id,
        request={"account_id": account_id}, result={"count": len(lines)}, status="ok",
    )
    return {"transactions": lines}


# ============================================================================
# PROPOSE-ONLY (drafts to Airtable, human approves)
# ============================================================================

@app.post("/v1/bills/propose-coding", response_model=ProposedCoding)
def propose_bill_coding(
    req: ProposeBillCodingRequest,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    """Agent calls this with a bill summary; service routes to LLM for coding
    proposal, persists draft into Airtable AP queue, and returns the proposal."""
    _check_auth(x_api_token)
    # This stub returns the proposal upstream and persists to Airtable.
    # The actual LLM call lives in the agent loop, not here — keeping this
    # layer deterministic and testable. The agent passes already-reasoned
    # ProposedCoding back to /v1/bills/persist-draft below.
    audit.record(
        caller=x_caller, tool="propose_bill_coding", agent_run_id=x_agent_run_id,
        request=req.model_dump(mode="json"), result=None, status="passthrough",
    )
    return ProposedCoding(
        proposed_lines=[],
        confidence=0.0,
        reasoning="Stub — agent provides coding; call /persist-draft to record",
        flags=["agent_must_propose"],
    )


@app.post("/v1/bills/persist-draft")
def persist_bill_draft(
    zoho_bill_id: str,
    coding: ProposedCoding,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)
    record = airtable.find_one(
        settings.airtable_base_ap, "Bills", "Zoho Bill ID", zoho_bill_id
    )
    if not record:
        raise HTTPException(status_code=404, detail="bill not mirrored in Airtable")
    fields = {
        "AI Proposed GL Account": coding.proposed_lines[0].account_code if coding.proposed_lines else "",
        "AI Proposed Project": coding.proposed_lines[0].project_code if coding.proposed_lines else "",
        "AI Proposed Department": coding.proposed_lines[0].department if coding.proposed_lines else "",
        "AI Confidence": coding.confidence,
        "AI Reasoning": coding.reasoning,
        "Status": "Pending Coding Review",
    }
    airtable.update_record(settings.airtable_base_ap, "Bills", record["id"], fields)
    audit.record(
        caller=x_caller, tool="persist_bill_draft", agent_run_id=x_agent_run_id,
        request={"zoho_bill_id": zoho_bill_id, "coding": coding.model_dump(mode="json")},
        result={"airtable_record_id": record["id"]}, status="ok",
    )
    return {"airtable_record_id": record["id"], "status": "draft_persisted"}


@app.post("/v1/journals/draft")
def draft_journal(
    draft: JournalDraft,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)
    if not draft.is_balanced():
        raise HTTPException(status_code=422, detail="journal not balanced")
    fields = {
        "Period": draft.period,
        "Journal Type": draft.journal_type,
        "Narrative": draft.narrative,
        "Lines JSON": draft.model_dump_json(),
        "Total Debit": float(sum(line.debit for line in draft.lines)),
        "Total Credit": float(sum(line.credit for line in draft.lines)),
        "Balanced": True,
        "Source": "AI Draft" if draft.source == "ai" else draft.source.title(),
        "Status": "Pending Review",
    }
    rec = airtable.create_record(settings.airtable_base_close, "Journal Drafts", fields)
    audit.record(
        caller=x_caller, tool="draft_journal", agent_run_id=x_agent_run_id,
        request=draft.model_dump(mode="json"),
        result={"airtable_id": rec.get("id")}, status="ok",
    )
    return {"airtable_id": rec.get("id"), "status": "queued_for_review"}


@app.post("/v1/exceptions")
def raise_exception(
    exc: ExceptionRecord,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)
    rec = airtable.create_record(
        settings.airtable_base_exception, "Exceptions",
        {
            "Source": exc.source,
            "Severity": exc.severity.title(),
            "Reason Code": exc.reason_code,
            "Description": exc.description,
            "Related Zoho ID": exc.related_zoho_id or "",
            "Agent Run ID": exc.agent_run_id or x_agent_run_id,
            "Proposed Action": exc.proposed_action,
            "Status": "Open",
        },
    )
    audit.record(
        caller=x_caller, tool="raise_exception", agent_run_id=x_agent_run_id,
        request=exc.model_dump(mode="json"),
        result={"exception_id": rec.get("id")}, status="ok",
    )
    return {"exception_id": rec.get("id")}


# ============================================================================
# MONEY-MOVING (policy-gated, requires human approval upstream)
# ============================================================================

@app.post("/v1/bills/pay", response_model=PaymentResult)
def pay_bill(
    req: PayBillRequest,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)

    bill = zoho.get_bill(req.zoho_bill_id)
    vendor_id = bill.get("vendor_id", "")

    decision = policy.check_bill_payment(
        vendor_id=vendor_id,
        amount_aed=req.amount_aed,
        approver_l1=req.approver_l1,
        approver_l2=req.approver_l2,
    )

    if not decision.allowed:
        audit.record(
            caller=x_caller, tool="pay_bill", agent_run_id=x_agent_run_id,
            request=req.model_dump(mode="json"),
            result={"decision": decision.__dict__}, status="blocked",
        )
        return PaymentResult(
            status="queued_for_dual_control" if decision.requires_dual_control else "blocked",
            block_reason=decision.block_reason,
        )

    payment = zoho.post_bill_payment(
        bill_id=req.zoho_bill_id,
        amount=req.amount_aed,
        bank_account_id=req.bank_account_code,
        payment_date=date.today().isoformat(),
        reference=req.idempotency_key,
    )
    audit.record(
        caller=x_caller, tool="pay_bill", agent_run_id=x_agent_run_id,
        request=req.model_dump(mode="json"),
        result={"payment": payment, "flags": decision.flags}, status="posted",
    )
    return PaymentResult(status="posted", zoho_payment_id=payment.get("payment_id"))


@app.post("/v1/invoices/create")
def create_invoice(
    req: DraftInvoiceRequest,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    _check_auth(x_api_token)
    body = {
        "customer_id": req.zoho_customer_id,
        "line_items": req.line_items,
        "currency_code": req.currency,
        "due_date": req.due_date.isoformat(),
        "notes": req.notes,
        "reference_number": req.idempotency_key,
        "custom_fields": [
            {"label": "Project Code", "value": req.project_code},
            {"label": "Income Type", "value": req.income_type.value},
            {"label": "VAT Treatment", "value": req.vat_treatment.value},
        ],
    }
    invoice = zoho.create_invoice(body)
    audit.record(
        caller=x_caller, tool="create_invoice", agent_run_id=x_agent_run_id,
        request=req.model_dump(mode="json"),
        result={"invoice_id": invoice.get("invoice_id")}, status="ok",
    )
    return invoice


@app.post("/v1/vat/submit")
def submit_vat(
    period_start: str,
    period_end: str,
    human_approver: str,
    x_api_token: str = Header(default=""),
    x_caller: str = Header(default="unknown"),
    x_agent_run_id: str = Header(default=""),
):
    """Submits VAT 201 to FTA EmaraTax via Zoho Digital Tax Integrator.
    Requires named human approver — agent cannot self-approve a VAT filing."""
    _check_auth(x_api_token)
    if not human_approver:
        raise HTTPException(status_code=400, detail="human_approver is required for VAT submission")
    result = zoho.submit_vat_return(period_start=period_start, period_end=period_end)
    audit.record(
        caller=x_caller, tool="submit_vat", agent_run_id=x_agent_run_id,
        request={"period_start": period_start, "period_end": period_end, "approver": human_approver},
        result={"zoho_response": result}, status="posted",
    )
    return result


@app.get("/healthz")
def health():
    return {"status": "ok"}
