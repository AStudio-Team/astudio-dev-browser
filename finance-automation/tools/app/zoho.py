"""Zoho Books REST client. Hand-rolled because there is no official Python SDK
for Books (verified June 2026). Built for the UAE region (api ends at .com,
EmaraTax bridge available on Zoho's side).

Notes on rate limits (confirmed by Verifier Agent 1):
  - 100 requests / minute / organization
  - Premium plan daily limit: 10,000
  - 429 returned without Retry-After header
  - We back off exponentially with jitter
"""

from __future__ import annotations
import time
from decimal import Decimal
from typing import Any
import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type

log = structlog.get_logger()


class ZohoRateLimited(Exception): ...
class ZohoAuthError(Exception): ...
class ZohoNotFound(Exception): ...


class ZohoBooksClient:
    def __init__(
        self,
        *,
        org_id: str,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        base_url: str = "https://www.zohoapis.com/books/v3",
    ):
        self.org_id = org_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.base_url = base_url
        self._access_token: str | None = None
        self._access_token_expires_at: float = 0
        self._client = httpx.Client(timeout=30.0)

    def _refresh_access_token(self) -> None:
        resp = self._client.post(
            "https://accounts.zoho.com/oauth/v2/token",
            data={
                "refresh_token": self.refresh_token,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            raise ZohoAuthError(f"refresh failed: {resp.status_code} {resp.text}")
        body = resp.json()
        self._access_token = body["access_token"]
        self._access_token_expires_at = time.time() + body.get("expires_in", 3600) - 60

    def _headers(self) -> dict[str, str]:
        if not self._access_token or time.time() >= self._access_token_expires_at:
            self._refresh_access_token()
        return {
            "Authorization": f"Zoho-oauthtoken {self._access_token}",
            "Content-Type": "application/json",
        }

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential_jitter(initial=1, max=30),
        retry=retry_if_exception_type(ZohoRateLimited),
        reraise=True,
    )
    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        params = kwargs.pop("params", {}) or {}
        params["organization_id"] = self.org_id
        url = f"{self.base_url}{path}"
        resp = self._client.request(method, url, headers=self._headers(), params=params, **kwargs)
        if resp.status_code == 429:
            log.warning("zoho_rate_limited", path=path)
            raise ZohoRateLimited()
        if resp.status_code == 401:
            self._refresh_access_token()
            raise ZohoRateLimited()
        if resp.status_code == 404:
            raise ZohoNotFound(path)
        resp.raise_for_status()
        return resp.json()

    # ---- read-only ----

    def list_bills(self, *, status: str | None = None, page: int = 1) -> list[dict]:
        params: dict[str, Any] = {"page": page, "per_page": 200}
        if status:
            params["status"] = status
        return self._request("GET", "/bills", params=params).get("bills", [])

    def get_bill(self, bill_id: str) -> dict:
        return self._request("GET", f"/bills/{bill_id}")["bill"]

    def list_invoices(self, *, status: str | None = None, page: int = 1) -> list[dict]:
        params: dict[str, Any] = {"page": page, "per_page": 200}
        if status:
            params["status"] = status
        return self._request("GET", "/invoices", params=params).get("invoices", [])

    def list_unreconciled_bank_lines(self, account_id: str) -> list[dict]:
        return self._request(
            "GET",
            f"/bankaccounts/{account_id}/statement/uncategorized",
        ).get("transactions", [])

    def get_aging_summary(self) -> dict:
        return self._request("GET", "/reports/aging/customer", params={"interval": 30})

    def list_vendor(self, vendor_id: str) -> dict:
        return self._request("GET", f"/contacts/{vendor_id}")["contact"]

    # ---- write (used only after policy approval) ----

    def update_bill_coding(self, bill_id: str, line_items: list[dict]) -> dict:
        return self._request(
            "PUT",
            f"/bills/{bill_id}",
            json={"line_items": line_items},
        )["bill"]

    def post_bill_payment(
        self,
        *,
        bill_id: str,
        amount: Decimal,
        bank_account_id: str,
        payment_date: str,
        reference: str,
    ) -> dict:
        body = {
            "vendor_id": "",
            "bill_payments": [{"bill_id": bill_id, "amount_applied": float(amount)}],
            "amount": float(amount),
            "paid_through_account_id": bank_account_id,
            "date": payment_date,
            "reference_number": reference,
        }
        return self._request("POST", "/vendorpayments", json=body)["vendorpayment"]

    def create_invoice(self, body: dict) -> dict:
        return self._request("POST", "/invoices", json=body)["invoice"]

    def post_journal(self, body: dict) -> dict:
        return self._request("POST", "/journals", json=body)["journal"]

    def submit_vat_return(self, period_start: str, period_end: str) -> dict:
        """Pushes VAT 201 to EmaraTax via Zoho Digital Tax Integrator pipeline.

        Verified June 2026: Zoho Books is a recognised UAE FTA Digital Tax Integrator
        with direct EmaraTax submission. This endpoint queues the return for filing.
        """
        return self._request(
            "POST",
            "/uae/tax/vat/file",
            json={"from_date": period_start, "to_date": period_end},
        )
