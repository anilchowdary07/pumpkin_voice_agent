from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_roles
from app.database import get_db
from app.models import AuditLog, Business, BusinessAIConfig, PhoneNumber, User
from app.schemas import (
    AIConfigOut,
    AIConfigUpdate,
    BusinessOut,
    BusinessUpdate,
    PhoneNumberCreate,
    PhoneNumberOut,
)
from app.workers.compliance import normalize_indian_phone

router = APIRouter(prefix="/api/business", tags=["business"])


@router.get("", response_model=BusinessOut)
def get_business(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    business = db.get(Business, current_user.business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found.")
    return BusinessOut.model_validate(business)


@router.put("", response_model=BusinessOut)
def update_business(
    payload: BusinessUpdate,
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    business = db.get(Business, current_user.business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(business, field, value)

    db.add(
        AuditLog(
            business_id=business.id,
            actor_type="user",
            actor_id=current_user.id,
            action="business_profile_updated",
            details_json={"fields": list(update_data.keys())},
        )
    )
    db.commit()
    db.refresh(business)
    return BusinessOut.model_validate(business)


@router.get("/ai-config", response_model=AIConfigOut)
def get_ai_config(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    config = db.scalar(
        select(BusinessAIConfig).where(BusinessAIConfig.business_id == current_user.business_id)
    )
    if not config:
        config = BusinessAIConfig(business_id=current_user.business_id)
        db.add(config)
        db.commit()
        db.refresh(config)
    return AIConfigOut.model_validate(config)


@router.put("/ai-config", response_model=AIConfigOut)
def update_ai_config(
    payload: AIConfigUpdate,
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    config = db.scalar(
        select(BusinessAIConfig).where(BusinessAIConfig.business_id == current_user.business_id)
    )
    if not config:
        config = BusinessAIConfig(business_id=current_user.business_id)
        db.add(config)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(config, field, value)

    db.add(
        AuditLog(
            business_id=current_user.business_id,
            actor_type="user",
            actor_id=current_user.id,
            action="ai_config_updated",
            details_json={"fields": list(update_data.keys())},
        )
    )
    db.commit()
    db.refresh(config)
    return AIConfigOut.model_validate(config)


@router.get("/phone-numbers", response_model=List[PhoneNumberOut])
def list_phone_numbers(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(PhoneNumber)
        .where(PhoneNumber.business_id == current_user.business_id)
        .order_by(PhoneNumber.created_at.desc())
    ).all()
    return [PhoneNumberOut.model_validate(r) for r in rows]


@router.post("/phone-numbers", response_model=PhoneNumberOut, status_code=status.HTTP_201_CREATED)
def add_phone_number(
    payload: PhoneNumberCreate,
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    try:
        normalized = normalize_indian_phone(payload.phone_number, allow_service_series=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    existing = db.scalar(select(PhoneNumber).where(PhoneNumber.phone_number == normalized))
    if existing:
        raise HTTPException(status_code=409, detail="Phone number is already assigned to a workspace.")

    row = PhoneNumber(
        business_id=current_user.business_id,
        provider=payload.provider,
        phone_number=normalized,
        label=payload.label,
        number_series=payload.number_series,
        purpose=payload.purpose,
    )
    db.add(row)
    db.add(
        AuditLog(
            business_id=current_user.business_id,
            actor_type="user",
            actor_id=current_user.id,
            action="phone_number_added",
            details_json={"phone_number": normalized, "provider": payload.provider, "series": payload.number_series},
        )
    )
    db.commit()
    db.refresh(row)
    return PhoneNumberOut.model_validate(row)


@router.delete("/phone-numbers/{number_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_phone_number(
    number_id: str,
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    row = db.get(PhoneNumber, number_id)
    if not row or row.business_id != current_user.business_id:
        raise HTTPException(status_code=404, detail="Phone number not found.")
    db.delete(row)
    db.commit()
