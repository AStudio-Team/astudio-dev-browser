"""Bootstrap script that creates the 6 Airtable bases from the schema JSON files.

Run once during initial setup:

    python bootstrap.py --airtable-api-key <key> --workspace-id wspXXXX

Requires the Airtable API key to have schema-write permission (Personal Access Token
with `schema.bases:write` scope or an OAuth app with the equivalent).
"""

from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
import httpx


SCHEMA_DIR = Path(__file__).parent / "schemas"


AIRTABLE_TYPE_MAP = {
    "singleLineText": {"type": "singleLineText"},
    "multilineText": {"type": "multilineText"},
    "email": {"type": "email"},
    "url": {"type": "url"},
    "phoneNumber": {"type": "phoneNumber"},
    "number": {"type": "number", "options": {"precision": 0}},
    "currency": {"type": "currency", "options": {"precision": 2, "symbol": ""}},
    "checkbox": {"type": "checkbox", "options": {"icon": "check", "color": "greenBright"}},
    "date": {"type": "date", "options": {"dateFormat": {"name": "iso"}}},
    "dateTime": {"type": "dateTime", "options": {"dateFormat": {"name": "iso"}, "timeFormat": {"name": "24hour"}, "timeZone": "Asia/Dubai"}},
    "createdTime": {"type": "createdTime"},
    "lastModifiedTime": {"type": "lastModifiedTime"},
    "autoNumber": {"type": "autoNumber"},
    "multipleAttachments": {"type": "multipleAttachments"},
}


def field_payload(field: dict) -> dict:
    name = field["name"]
    t = field["type"]
    if t in AIRTABLE_TYPE_MAP:
        payload = {"name": name, **AIRTABLE_TYPE_MAP[t]}
    elif t == "singleSelect":
        payload = {
            "name": name,
            "type": "singleSelect",
            "options": {"choices": [{"name": o} for o in field["options"]]},
        }
    elif t == "multipleSelects":
        payload = {
            "name": name,
            "type": "multipleSelects",
            "options": {"choices": [{"name": o} for o in field["options"]]},
        }
    elif t == "multipleRecordLinks":
        payload = {"name": name, "type": "multipleRecordLinks", "options": {"linkedTableId": field["linked_table"]}}
    else:
        raise ValueError(f"Unsupported field type: {t}")
    if field.get("description"):
        payload["description"] = field["description"]
    return payload


def create_base(client: httpx.Client, workspace_id: str, schema: dict) -> str:
    body = {
        "name": schema["name"],
        "workspaceId": workspace_id,
        "tables": [
            {
                "name": table["name"],
                "description": table.get("description", ""),
                "fields": [field_payload(f) for f in table["fields"]],
            }
            for table in schema["tables"]
        ],
    }
    resp = client.post("https://api.airtable.com/v0/meta/bases", json=body)
    resp.raise_for_status()
    return resp.json()["id"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--airtable-api-key", required=True)
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    schemas = sorted(SCHEMA_DIR.glob("*.json"))
    if not schemas:
        print("No schemas found", file=sys.stderr)
        return 1

    headers = {"Authorization": f"Bearer {args.airtable_api_key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=30.0, headers=headers) as client:
        created: dict[str, str] = {}
        for path in schemas:
            schema = json.loads(path.read_text())
            print(f"Creating base: {schema['name']} (from {path.name})")
            if args.dry_run:
                print(f"  [DRY] Would create {len(schema['tables'])} tables")
                continue
            base_id = create_base(client, args.workspace_id, schema)
            created[schema["name"]] = base_id
            print(f"  -> base_id={base_id}")

        if not args.dry_run:
            print("\nEnvironment variables to set on the tools service:")
            env_keys = {
                "AP Approval Queue": "AIRTABLE_BASE_AP",
                "AR Pipeline": "AIRTABLE_BASE_AR",
                "Expense Triage": "AIRTABLE_BASE_EXPENSE",
                "Vendor Onboarding & KYC": "AIRTABLE_BASE_VENDOR",
                "Month-End Punch List": "AIRTABLE_BASE_CLOSE",
                "Exception Log": "AIRTABLE_BASE_EXCEPTION",
            }
            for name, base_id in created.items():
                env = env_keys.get(name, "AIRTABLE_BASE_UNKNOWN")
                print(f"  {env}={base_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
