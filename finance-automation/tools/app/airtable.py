"""Airtable client.

Rate limit ceiling (verified): 5 requests/sec/base. We throttle per-base, not global,
since each finance base is independent."""

from __future__ import annotations
import threading
import time
from typing import Any
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type


class AirtableRateLimited(Exception): ...


class _PerBaseThrottle:
    def __init__(self, rate_per_sec: int = 5):
        self._lock = threading.Lock()
        self._last_calls: dict[str, list[float]] = {}
        self.rate = rate_per_sec

    def wait(self, base_id: str) -> None:
        with self._lock:
            now = time.monotonic()
            calls = self._last_calls.setdefault(base_id, [])
            self._last_calls[base_id] = [t for t in calls if now - t < 1.0]
            if len(self._last_calls[base_id]) >= self.rate:
                sleep_for = 1.0 - (now - self._last_calls[base_id][0])
                if sleep_for > 0:
                    time.sleep(sleep_for)
            self._last_calls[base_id].append(time.monotonic())


class AirtableClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.airtable.com/v0"
        self._client = httpx.Client(timeout=30.0)
        self._throttle = _PerBaseThrottle(rate_per_sec=5)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential_jitter(initial=1, max=15),
        retry=retry_if_exception_type(AirtableRateLimited),
        reraise=True,
    )
    def _request(self, method: str, base_id: str, table: str, **kwargs) -> dict[str, Any]:
        self._throttle.wait(base_id)
        url = f"{self.base_url}/{base_id}/{table}"
        resp = self._client.request(method, url, headers=self._headers(), **kwargs)
        if resp.status_code == 429:
            raise AirtableRateLimited()
        resp.raise_for_status()
        return resp.json()

    def create_record(self, base_id: str, table: str, fields: dict) -> dict:
        return self._request("POST", base_id, table, json={"fields": fields})

    def update_record(self, base_id: str, table: str, record_id: str, fields: dict) -> dict:
        return self._request("PATCH", base_id, table, json={"records": [{"id": record_id, "fields": fields}]})

    def query(self, base_id: str, table: str, filter_formula: str | None = None) -> list[dict]:
        params = {}
        if filter_formula:
            params["filterByFormula"] = filter_formula
        return self._request("GET", base_id, table, params=params).get("records", [])

    def find_one(self, base_id: str, table: str, field: str, value: str) -> dict | None:
        records = self.query(base_id, table, filter_formula=f"{{{field}}}='{value}'")
        return records[0] if records else None
