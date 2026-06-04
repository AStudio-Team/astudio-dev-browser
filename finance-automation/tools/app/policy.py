"""Policy enforcement layer. Hard rules that override any agent decision.

Design principle: the agent PROPOSES, policy DISPOSES. No agent autonomy
on money-moving actions above thresholds, ever. Vendor bank detail
changes are completely human-only (handled outside this module)."""

from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class PolicyConfig:
    max_single_bill_payment_aed: Decimal
    max_daily_payment_aed: Decimal
    dual_control_threshold_aed: Decimal
    new_vendor_payment_block_days: int


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    requires_dual_control: bool
    block_reason: str | None
    flags: list[str]


class VendorLookup(Protocol):
    def vendor_first_seen(self, vendor_id: str) -> date | None: ...
    def daily_payments_total_aed(self, on_date: date) -> Decimal: ...
    def vendor_in_sanctions_block(self, vendor_id: str) -> bool: ...


class PolicyEngine:
    def __init__(self, config: PolicyConfig, lookup: VendorLookup):
        self.config = config
        self.lookup = lookup

    def check_bill_payment(
        self,
        *,
        vendor_id: str,
        amount_aed: Decimal,
        approver_l1: str,
        approver_l2: str | None,
        on_date: date | None = None,
    ) -> PolicyDecision:
        on_date = on_date or date.today()
        flags: list[str] = []

        if self.lookup.vendor_in_sanctions_block(vendor_id):
            return PolicyDecision(
                allowed=False,
                requires_dual_control=False,
                block_reason="Vendor is on sanctions block list",
                flags=["sanctions_block"],
            )

        first_seen = self.lookup.vendor_first_seen(vendor_id)
        if first_seen is None:
            return PolicyDecision(
                allowed=False,
                requires_dual_control=True,
                block_reason="Vendor not onboarded — complete KYC first",
                flags=["unknown_vendor"],
            )

        age_days = (on_date - first_seen).days
        if age_days < self.config.new_vendor_payment_block_days:
            flags.append(f"new_vendor_{age_days}d")
            return PolicyDecision(
                allowed=False,
                requires_dual_control=True,
                block_reason=(
                    f"Vendor onboarded {age_days} days ago; "
                    f"minimum age for automated payments is {self.config.new_vendor_payment_block_days} days"
                ),
                flags=flags,
            )

        if amount_aed > self.config.max_single_bill_payment_aed:
            return PolicyDecision(
                allowed=False,
                requires_dual_control=True,
                block_reason=(
                    f"Amount AED {amount_aed} exceeds hard cap of "
                    f"AED {self.config.max_single_bill_payment_aed}; CFO approval required outside this tool"
                ),
                flags=["above_hard_cap"],
            )

        daily_total = self.lookup.daily_payments_total_aed(on_date)
        if daily_total + amount_aed > self.config.max_daily_payment_aed:
            return PolicyDecision(
                allowed=False,
                requires_dual_control=True,
                block_reason=(
                    f"Daily payment cap AED {self.config.max_daily_payment_aed} would be exceeded "
                    f"(used today: AED {daily_total}, requested: AED {amount_aed})"
                ),
                flags=["daily_cap_exceeded"],
            )

        requires_dual = amount_aed >= self.config.dual_control_threshold_aed

        if requires_dual and not approver_l2:
            return PolicyDecision(
                allowed=False,
                requires_dual_control=True,
                block_reason=(
                    f"Amount AED {amount_aed} requires dual control "
                    f"(threshold AED {self.config.dual_control_threshold_aed}); L2 approver missing"
                ),
                flags=["dual_control_required"],
            )

        if approver_l2 and approver_l1 == approver_l2:
            return PolicyDecision(
                allowed=False,
                requires_dual_control=True,
                block_reason="L1 and L2 approvers must be different individuals",
                flags=["segregation_of_duties_violation"],
            )

        return PolicyDecision(
            allowed=True,
            requires_dual_control=requires_dual,
            block_reason=None,
            flags=flags,
        )
