"""Immutable audit log writer. Every (caller, tool, request, result) tuple goes to S3 Object Lock.
7-year retention. Append-only. This is the auditor's record."""

from __future__ import annotations
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any
import boto3
import structlog

log = structlog.get_logger()


class AuditLogger:
    def __init__(self, bucket: str, region: str):
        self.bucket = bucket
        self.client = boto3.client("s3", region_name=region) if bucket else None

    def record(
        self,
        *,
        caller: str,
        tool: str,
        request: dict[str, Any],
        result: dict[str, Any] | None,
        status: str,
        agent_run_id: str | None = None,
    ) -> str:
        ts = datetime.now(timezone.utc)
        record_id = str(uuid.uuid4())
        payload = {
            "record_id": record_id,
            "timestamp": ts.isoformat(),
            "caller": caller,
            "tool": tool,
            "agent_run_id": agent_run_id,
            "status": status,
            "request": request,
            "result": result,
        }
        body = json.dumps(payload, sort_keys=True, default=str).encode()
        payload["content_hash"] = hashlib.sha256(body).hexdigest()
        final_body = json.dumps(payload, sort_keys=True, default=str).encode()

        key = f"{ts.strftime('%Y/%m/%d/%H')}/{record_id}.json"

        if self.client:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=final_body,
                ContentType="application/json",
                ObjectLockMode="COMPLIANCE",
                ObjectLockRetainUntilDate=ts.replace(year=ts.year + 7),
            )
        else:
            log.warning("audit_log_local_only", record_id=record_id, key=key)

        log.info("audit_recorded", record_id=record_id, tool=tool, status=status)
        return record_id
