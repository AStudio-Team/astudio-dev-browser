from functools import lru_cache
from pydantic import BaseModel
import os


class Settings(BaseModel):
    zoho_org_id: str = os.environ.get("ZOHO_ORG_ID", "")
    zoho_client_id: str = os.environ.get("ZOHO_CLIENT_ID", "")
    zoho_client_secret: str = os.environ.get("ZOHO_CLIENT_SECRET", "")
    zoho_refresh_token: str = os.environ.get("ZOHO_REFRESH_TOKEN", "")
    zoho_region: str = os.environ.get("ZOHO_REGION", "ae")
    zoho_base_url: str = os.environ.get("ZOHO_BASE_URL", "https://www.zohoapis.com/books/v3")

    airtable_api_key: str = os.environ.get("AIRTABLE_API_KEY", "")
    airtable_base_ap: str = os.environ.get("AIRTABLE_BASE_AP", "")
    airtable_base_ar: str = os.environ.get("AIRTABLE_BASE_AR", "")
    airtable_base_expense: str = os.environ.get("AIRTABLE_BASE_EXPENSE", "")
    airtable_base_vendor: str = os.environ.get("AIRTABLE_BASE_VENDOR", "")
    airtable_base_close: str = os.environ.get("AIRTABLE_BASE_CLOSE", "")
    airtable_base_exception: str = os.environ.get("AIRTABLE_BASE_EXCEPTION", "")

    audit_bucket: str = os.environ.get("AUDIT_BUCKET", "astudio-finance-audit")
    audit_region: str = os.environ.get("AUDIT_REGION", "me-central-1")

    api_token: str = os.environ.get("API_TOKEN", "")

    # Hard policy ceilings — never exceeded regardless of agent intent
    max_single_bill_payment_aed: float = float(os.environ.get("POLICY_MAX_BILL_AED", "25000"))
    max_daily_payment_aed: float = float(os.environ.get("POLICY_MAX_DAILY_AED", "100000"))
    dual_control_threshold_aed: float = float(os.environ.get("POLICY_DUAL_CONTROL_AED", "10000"))
    new_vendor_payment_block_days: int = int(os.environ.get("POLICY_NEW_VENDOR_BLOCK_DAYS", "30"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
