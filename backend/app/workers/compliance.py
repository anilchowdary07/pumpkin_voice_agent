from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Business, Call, Customer, PhoneNumber

IST = ZoneInfo("Asia/Kolkata")
ACTIVE_CALL_STATUSES = {"queued", "initiated", "ringing", "in_progress"}


def normalize_indian_phone(raw: str, allow_service_series: bool = False) -> str:
    """Normalize an Indian mobile/landline/DID number into E.164 (+91...) or clean service series."""
    cleaned = re.sub(r"[\s\-\(\)]+", "", (raw or "").strip())
    if not cleaned:
        raise ValueError("Phone number cannot be empty.")

    digits = cleaned[1:] if cleaned.startswith("+") else cleaned
    if not digits.isdigit():
        raise ValueError(f"Invalid phone number format: '{raw}'.")

    # Service series like 140xxxxxxx, 1600xxxxxx, 1601xxxxxx, or 1800xxxxxxx
    if allow_service_series and digits.startswith(("140", "1600", "1601", "1800")) and 9 <= len(digits) <= 12:
        return f"+91{digits}" if not cleaned.startswith("+91") else f"+{digits}"

    # 10-digit Indian mobile number (6-9)
    if len(digits) == 10 and digits[0] in {"6", "7", "8", "9"}:
        return f"+91{digits}"
    # 11-digit STD/mobile with leading 0
    if len(digits) == 11 and digits.startswith("0") and digits[1] in {"6", "7", "8", "9"}:
        return f"+91{digits[1:]}"
    # 12-digit with 91 prefix
    if len(digits) == 12 and digits.startswith("91") and digits[2] in {"6", "7", "8", "9"}:
        return f"+{digits}"
    # Landline STD with 91 (11-12 digits total) or 0 prefix
    if allow_service_series and 10 <= len(digits) <= 13:
        if digits.startswith("91"):
            return f"+{digits}"
        if digits.startswith("0"):
            return f"+91{digits[1:]}"
        return f"+91{digits}"

    raise ValueError(
        f"Invalid Indian phone number '{raw}'. Expected 10-digit mobile starting with 6-9 or +91 format."
    )


@dataclass
class OutboundEligibilityResult:
    eligible: bool
    reason: str = ""


def check_ist_calling_window(target_dt: Optional[datetime] = None) -> OutboundEligibilityResult:
    settings = get_settings()
    dt = target_dt or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt_ist = dt.astimezone(IST)
    hour = dt_ist.hour
    start_h = settings.india_outbound_start_hour_ist
    end_h = settings.india_outbound_end_hour_ist
    if hour < start_h or hour >= end_h:
        return OutboundEligibilityResult(
            eligible=False,
            reason=f"Outside India IST calling window ({start_h:02d}:00–{end_h:00d}:00 IST; requested {dt_ist.strftime('%H:%M IST')}).",
        )
    return OutboundEligibilityResult(eligible=True)


def check_outbound_eligibility(
    db: Session,
    business: Business,
    customer: Customer,
    call_category: str,
    scheduled_at: Optional[datetime] = None,
    bypass_window_for_scheduling: bool = False,
) -> OutboundEligibilityResult:
    """Deterministic TRAI / Consent / DND / Rate-Limit / Duplicate-Call compliance check."""
    settings = get_settings()

    if customer.business_id != business.id:
        return OutboundEligibilityResult(False, "Customer does not belong to this business.")

    # 1. Consent & Opt-Out
    if customer.consent_status == "opted_out":
        return OutboundEligibilityResult(False, "Customer has opted out of outbound calls.")
    if customer.consent_status != "opted_in":
        return OutboundEligibilityResult(False, "Explicit opt-in consent is required before outbound calling.")

    # 2. TRAI DND / NCPR check for promotional calls
    if call_category == "promotional" and customer.dnd_status == "registered_dnd":
        return OutboundEligibilityResult(
            False, "Blocked by TRAI NCPR/DND rule: promotional calls cannot target DND-registered numbers."
        )

    if call_category == "promotional":
        has_140 = db.scalar(
            select(PhoneNumber).where(
                PhoneNumber.business_id == business.id,
                PhoneNumber.is_active.is_(True),
                PhoneNumber.number_series == "140",
            )
        )
        # Allow if business has no numbers configured yet during early test, or require 140 when numbers exist
        any_number = db.scalar(select(PhoneNumber).where(PhoneNumber.business_id == business.id))
        if any_number and not has_140:
            return OutboundEligibilityResult(
                False, "Promotional outbound calls in India require an active 140xx-series caller ID."
            )

    # 3. IST calling window
    if not bypass_window_for_scheduling:
        window_res = check_ist_calling_window(scheduled_at)
        if not window_res.eligible:
            return window_res

    # 4. Active duplicate call prevention
    active_call = db.scalar(
        select(Call).where(
            Call.business_id == business.id,
            Call.customer_id == customer.id,
            Call.status.in_(ACTIVE_CALL_STATUSES),
        )
    )
    if active_call:
        return OutboundEligibilityResult(False, f"Customer already has an active call ({active_call.status}).")

    # 5. Cooldown duplicate check
    cooldown_cutoff = datetime.now(timezone.utc) - timedelta(
        minutes=settings.default_duplicate_call_cooldown_minutes
    )
    recent_call = db.scalar(
        select(Call).where(
            Call.business_id == business.id,
            Call.customer_id == customer.id,
            Call.created_at >= cooldown_cutoff,
            Call.status != "cancelled",
        )
    )
    if recent_call:
        return OutboundEligibilityResult(
            False,
            f"Duplicate-call cooldown active ({settings.default_duplicate_call_cooldown_minutes} min).",
        )

    # 6. Daily tenant outbound call limit
    now_ist = datetime.now(IST)
    day_start_ist = now_ist.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    today_count = db.scalar(
        select(func.count(Call.id)).where(
            Call.business_id == business.id,
            Call.direction == "outbound",
            Call.created_at >= day_start_ist,
            Call.is_demo.is_(False),
        )
    ) or 0
    if today_count >= business.daily_call_limit:
        return OutboundEligibilityResult(
            False, f"Daily outbound call limit reached ({business.daily_call_limit}/day)."
        )

    return OutboundEligibilityResult(True, "Eligible")
