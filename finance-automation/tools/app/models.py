from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field


Currency = Literal["AED", "USD", "EUR", "GBP", "SAR"]


class VATTreatment(str, Enum):
    STANDARD = "Standard 5%"
    DESIGNATED_ZONE = "Designated Zone"
    REVERSE_CHARGE = "Reverse Charge"
    ZERO_RATED = "Zero-Rated"
    EXEMPT = "Exempt"
    OUT_OF_SCOPE = "Out-of-Scope"


class IncomeTypeTag(str, Enum):
    QFZP_QUALIFYING = "QFZP-Qualifying"
    QFZP_NON_QUALIFYING = "QFZP-Non-qualifying"
    MAINLAND_STANDARD = "Mainland-Standard"
    MAINLAND_SBR = "Mainland-SBR"
    OUT_OF_SCOPE = "Out-of-Scope"


class BillLine(BaseModel):
    account_code: str
    description: str
    quantity: Decimal = Decimal("1")
    rate: Decimal
    vat_treatment: VATTreatment
    project_code: str | None = None
    department: str | None = None
    income_type: IncomeTypeTag | None = None


class ProposeBillCodingRequest(BaseModel):
    zoho_bill_id: str
    vendor_name: str
    vendor_trade_license: str | None
    bill_date: date
    currency: Currency
    subtotal: Decimal
    vat_amount: Decimal
    description: str
    pdf_attachment_url: str | None = None


class ProposedCoding(BaseModel):
    proposed_lines: list[BillLine]
    confidence: float = Field(ge=0, le=1)
    reasoning: str
    flags: list[str] = []


class PayBillRequest(BaseModel):
    zoho_bill_id: str
    amount_aed: Decimal
    bank_account_code: str
    approver_l1: str
    approver_l2: str | None = None
    idempotency_key: str = Field(min_length=8)


class PaymentResult(BaseModel):
    status: Literal["posted", "blocked", "queued_for_dual_control"]
    zoho_payment_id: str | None = None
    block_reason: str | None = None


class DraftInvoiceRequest(BaseModel):
    zoho_customer_id: str
    project_code: str
    milestone_name: str
    line_items: list[dict]
    currency: Currency
    income_type: IncomeTypeTag
    vat_treatment: VATTreatment
    due_date: date
    notes: str = ""
    idempotency_key: str = Field(min_length=8)


class JournalLine(BaseModel):
    account_code: str
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    description: str
    project_code: str | None = None
    department: str | None = None
    income_type: IncomeTypeTag | None = None


class JournalDraft(BaseModel):
    journal_type: str
    narrative: str
    period: str
    lines: list[JournalLine]
    source: Literal["rule", "ai", "manual"]

    def is_balanced(self) -> bool:
        total_debit = sum(line.debit for line in self.lines)
        total_credit = sum(line.credit for line in self.lines)
        return abs(total_debit - total_credit) < Decimal("0.01")


class ReconcileMatch(BaseModel):
    bank_transaction_id: str
    proposed_match_type: Literal["invoice_payment", "bill_payment", "transfer", "journal", "other"]
    proposed_match_id: str | None = None
    proposed_account_code: str | None = None
    confidence: float
    reasoning: str


class ExceptionRecord(BaseModel):
    source: str
    severity: Literal["info", "low", "medium", "high", "critical"]
    reason_code: str
    description: str
    related_zoho_id: str | None = None
    agent_run_id: str | None = None
    proposed_action: str
