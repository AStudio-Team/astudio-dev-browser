from datetime import date, timedelta
from decimal import Decimal
import pytest

from app.policy import PolicyConfig, PolicyDecision, PolicyEngine


class FakeLookup:
    def __init__(
        self,
        *,
        first_seen: date | None,
        daily_total: Decimal = Decimal("0"),
        sanctions: bool = False,
    ):
        self._first_seen = first_seen
        self._daily_total = daily_total
        self._sanctions = sanctions

    def vendor_first_seen(self, vendor_id: str) -> date | None:
        return self._first_seen

    def daily_payments_total_aed(self, on_date: date) -> Decimal:
        return self._daily_total

    def vendor_in_sanctions_block(self, vendor_id: str) -> bool:
        return self._sanctions


@pytest.fixture
def cfg() -> PolicyConfig:
    return PolicyConfig(
        max_single_bill_payment_aed=Decimal("25000"),
        max_daily_payment_aed=Decimal("100000"),
        dual_control_threshold_aed=Decimal("10000"),
        new_vendor_payment_block_days=30,
    )


def test_sanctions_block_overrides_everything(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=date(2020, 1, 1), sanctions=True))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("100"),
        approver_l1="a", approver_l2="b",
    )
    assert decision.allowed is False
    assert "sanctions" in decision.block_reason.lower()


def test_unknown_vendor_blocked(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=None))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("100"),
        approver_l1="a", approver_l2="b",
    )
    assert decision.allowed is False
    assert "kyc" in decision.block_reason.lower()


def test_new_vendor_within_block_window_blocked(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=date.today() - timedelta(days=10)))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("500"),
        approver_l1="a", approver_l2="b",
    )
    assert decision.allowed is False
    assert "10 days ago" in decision.block_reason


def test_amount_above_hard_cap_blocked(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=date(2020, 1, 1)))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("30000"),
        approver_l1="a", approver_l2="b",
    )
    assert decision.allowed is False
    assert "hard cap" in decision.block_reason.lower()


def test_daily_cap_blocks_marginal_overspend(cfg: PolicyConfig):
    engine = PolicyEngine(
        cfg, FakeLookup(first_seen=date(2020, 1, 1), daily_total=Decimal("95000")),
    )
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("8000"),
        approver_l1="a", approver_l2="b",
    )
    assert decision.allowed is False
    assert "daily" in decision.block_reason.lower()


def test_dual_control_threshold_requires_l2(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=date(2020, 1, 1)))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("15000"),
        approver_l1="alice", approver_l2=None,
    )
    assert decision.allowed is False
    assert "dual control" in decision.block_reason.lower()


def test_l1_and_l2_must_differ(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=date(2020, 1, 1)))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("15000"),
        approver_l1="alice", approver_l2="alice",
    )
    assert decision.allowed is False
    assert "different" in decision.block_reason.lower()


def test_clean_path_under_dual_control(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=date(2020, 1, 1)))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("5000"),
        approver_l1="alice", approver_l2=None,
    )
    assert decision.allowed is True
    assert decision.requires_dual_control is False


def test_clean_path_with_dual_control(cfg: PolicyConfig):
    engine = PolicyEngine(cfg, FakeLookup(first_seen=date(2020, 1, 1)))
    decision = engine.check_bill_payment(
        vendor_id="v1", amount_aed=Decimal("20000"),
        approver_l1="alice", approver_l2="bob",
    )
    assert decision.allowed is True
    assert decision.requires_dual_control is True
