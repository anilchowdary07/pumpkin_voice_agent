import csv
from datetime import datetime, timezone
import io
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
import openpyxl
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_roles
from app.database import get_db
from app.models import AuditLog, Call, Customer, User
from app.schemas import CallOut, CustomerCreate, CustomerOut, CustomerUpdate
from app.workers.compliance import normalize_indian_phone

router = APIRouter(prefix="/api/customers", tags=["customers"])


def _normalize_col(name: str) -> str:
    return (name or "").strip().lower().replace(" ", "_").replace("-", "_")


def _parse_bool_consent(raw: str) -> str:
    val = (raw or "").strip().lower()
    if val in {"opted_in", "yes", "true", "1", "y", "consented"}:
        return "opted_in"
    if val in {"opted_out", "no", "false", "0", "n", "stop", "dnc"}:
        return "opted_out"
    return "pending"


def _parse_dnd(raw: str) -> str:
    val = (raw or "").strip().lower()
    if val in {"registered_dnd", "dnd", "yes", "true", "1"}:
        return "registered_dnd"
    if val in {"non_dnd", "no", "false", "0", "clear"}:
        return "non_dnd"
    return "unknown"


@router.get("", response_model=List[CustomerOut])
def list_customers(
    search: Optional[str] = Query(default=None),
    consent_status: Optional[str] = Query(default=None),
    dnd_status: Optional[str] = Query(default=None),
    include_demo: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Customer).where(Customer.business_id == current_user.business_id)
    if not include_demo:
        stmt = stmt.where(Customer.is_demo.is_(False))
    if consent_status:
        stmt = stmt.where(Customer.consent_status == consent_status)
    if dnd_status:
        stmt = stmt.where(Customer.dnd_status == dnd_status)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.full_name.ilike(pattern),
                Customer.phone_e164.ilike(pattern),
                Customer.city.ilike(pattern),
                Customer.email.ilike(pattern),
            )
        )
    rows = db.scalars(stmt.order_by(Customer.created_at.desc())).all()
    return [CustomerOut.model_validate(r) for r in rows]


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    current_user: User = Depends(require_roles(["owner", "admin", "operator"])),
    db: Session = Depends(get_db),
):
    try:
        phone_e164 = normalize_indian_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    existing = db.scalar(
        select(Customer).where(
            Customer.business_id == current_user.business_id,
            Customer.phone_e164 == phone_e164,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail=f"Customer with phone {phone_e164} already exists.")

    customer = Customer(
        business_id=current_user.business_id,
        full_name=payload.full_name.strip(),
        phone_e164=phone_e164,
        email=payload.email.strip(),
        preferred_language=payload.preferred_language,
        city=payload.city.strip(),
        tags_json=payload.tags_json,
        consent_status=payload.consent_status,
        consent_source=payload.consent_source,
        consent_updated_at=datetime.now(timezone.utc) if payload.consent_status != "pending" else None,
        dnd_status=payload.dnd_status,
        notes=payload.notes,
    )
    db.add(customer)
    db.add(
        AuditLog(
            business_id=current_user.business_id,
            actor_type="user",
            actor_id=current_user.id,
            action="customer_created",
            details_json={"phone_e164": phone_e164, "consent_status": payload.consent_status},
        )
    )
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    current_user: User = Depends(require_roles(["owner", "admin", "operator"])),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, customer_id)
    if not customer or customer.business_id != current_user.business_id:
        raise HTTPException(status_code=404, detail="Customer not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "phone" in updates and updates["phone"] is not None:
        try:
            updates["phone_e164"] = normalize_indian_phone(updates.pop("phone"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if "consent_status" in updates:
        customer.consent_updated_at = datetime.now(timezone.utc)

    for k, v in updates.items():
        setattr(customer, k, v)

    db.add(
        AuditLog(
            business_id=current_user.business_id,
            actor_type="user",
            actor_id=current_user.id,
            action="customer_updated",
            details_json={"customer_id": customer.id, "fields": list(updates.keys())},
        )
    )
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(
    customer_id: str,
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, customer_id)
    if not customer or customer.business_id != current_user.business_id:
        raise HTTPException(status_code=404, detail="Customer not found.")
    db.delete(customer)
    db.commit()


@router.get("/{customer_id}/calls", response_model=List[CallOut])
def get_customer_calls(
    customer_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    customer = db.get(Customer, customer_id)
    if not customer or customer.business_id != current_user.business_id:
        raise HTTPException(status_code=404, detail="Customer not found.")
    calls = db.scalars(
        select(Call)
        .where(Call.business_id == current_user.business_id, Call.customer_id == customer_id)
        .order_by(Call.created_at.desc())
    ).all()
    return [
        CallOut(
            id=c.id,
            business_id=c.business_id,
            customer_id=c.customer_id,
            customer_name=customer.full_name,
            customer_phone=customer.phone_e164,
            campaign_id=c.campaign_id,
            direction=c.direction,
            call_purpose=c.call_purpose,
            call_category=c.call_category,
            provider=c.provider,
            provider_call_sid=c.provider_call_sid,
            from_number=c.from_number,
            to_number=c.to_number,
            status=c.status,
            started_at=c.started_at,
            answered_at=c.answered_at,
            ended_at=c.ended_at,
            duration_seconds=c.duration_seconds,
            recording_saved=c.recording_saved,
            escalation_requested=c.escalation_requested,
            escalation_reason=c.escalation_reason,
            human_followup_status=c.human_followup_status,
            summary_short=c.summary_short,
            attempt_number=c.attempt_number,
            estimated_ai_cost_inr=c.estimated_ai_cost_inr,
            estimated_telecom_cost_inr=c.estimated_telecom_cost_inr,
            total_cost_inr=c.total_cost_inr,
            error_message=c.error_message,
            is_demo=c.is_demo,
            created_at=c.created_at,
        )
        for c in calls
    ]


@router.post("/import")
async def import_customers(
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(["owner", "admin", "operator"])),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Import Indian customers from CSV or Excel (.xlsx) with strict +91 validation and consent tracking."""
    filename = (file.filename or "").lower()
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    rows_data: List[Dict[str, str]] = []
    if filename.endswith(".csv"):
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        for r in reader:
            rows_data.append({_normalize_col(k): (v or "").strip() for k, v in r.items() if k})
    elif filename.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        iter_rows = ws.iter_rows(values_only=True)
        headers_raw = next(iter_rows, None)
        if not headers_raw:
            raise HTTPException(status_code=400, detail="Excel sheet has no header row.")
        headers = [_normalize_col(str(h or "")) for h in headers_raw]
        for vals in iter_rows:
            if not vals or all(v is None or str(v).strip() == "" for v in vals):
                continue
            row_dict = {}
            for idx, h in enumerate(headers):
                if h:
                    v = vals[idx] if idx < len(vals) else ""
                    row_dict[h] = "" if v is None else str(v).strip()
            rows_data.append(row_dict)
    else:
        raise HTTPException(status_code=400, detail="Unsupported file format. Please upload .csv or .xlsx.")

    created = 0
    updated = 0
    errors: List[Dict[str, Any]] = []

    for idx, row in enumerate(rows_data, start=2):
        name = row.get("full_name") or row.get("name") or row.get("customer_name") or ""
        phone_raw = row.get("phone") or row.get("phone_number") or row.get("mobile") or row.get("phone_e164") or ""
        if not name or not phone_raw:
            errors.append({"row": idx, "error": "Missing name or phone column."})
            continue

        try:
            phone_e164 = normalize_indian_phone(phone_raw)
        except ValueError as exc:
            errors.append({"row": idx, "error": str(exc)})
            continue

        consent = _parse_bool_consent(row.get("consent_status") or row.get("consent") or "")
        dnd = _parse_dnd(row.get("dnd_status") or row.get("dnd") or "")
        lang = row.get("preferred_language") or row.get("language") or "en-IN"
        city = row.get("city") or ""
        email = row.get("email") or ""
        notes = row.get("notes") or ""
        consent_source = row.get("consent_source") or f"import:{file.filename}"

        existing = db.scalar(
            select(Customer).where(
                Customer.business_id == current_user.business_id,
                Customer.phone_e164 == phone_e164,
            )
        )
        if existing:
            existing.full_name = name
            if email:
                existing.email = email
            if city:
                existing.city = city
            if lang:
                existing.preferred_language = lang
            if row.get("consent_status") or row.get("consent"):
                existing.consent_status = consent
                existing.consent_source = consent_source
                existing.consent_updated_at = datetime.now(timezone.utc)
            if row.get("dnd_status") or row.get("dnd"):
                existing.dnd_status = dnd
            updated += 1
        else:
            db.add(
                Customer(
                    business_id=current_user.business_id,
                    full_name=name,
                    phone_e164=phone_e164,
                    email=email,
                    preferred_language=lang,
                    city=city,
                    consent_status=consent,
                    consent_source=consent_source,
                    consent_updated_at=datetime.now(timezone.utc) if consent != "pending" else None,
                    dnd_status=dnd,
                    notes=notes,
                )
            )
            created += 1

    db.add(
        AuditLog(
            business_id=current_user.business_id,
            actor_type="user",
            actor_id=current_user.id,
            action="customers_imported",
            details_json={"filename": file.filename, "created": created, "updated": updated, "errors": len(errors)},
        )
    )
    db.commit()

    return {
        "created": created,
        "updated": updated,
        "skipped_errors": errors[:50],
        "total_errors": len(errors),
    }
