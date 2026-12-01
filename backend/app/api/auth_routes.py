from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_user, hash_password, require_roles, verify_password
from app.database import get_db
from app.models import AuditLog, Business, BusinessAIConfig, User
from app.schemas import LoginRequest, RegisterRequest, TeamUserCreate, TokenResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_business(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    business = Business(name=payload.business_name.strip(), industry=payload.industry.strip())
    db.add(business)
    db.flush()

    ai_config = BusinessAIConfig(business_id=business.id)
    db.add(ai_config)

    user = User(
        business_id=business.id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="owner",
    )
    db.add(user)
    db.flush()

    db.add(
        AuditLog(
            business_id=business.id,
            actor_type="user",
            actor_id=user.id,
            action="business_registered",
            details_json={"business_name": business.name, "email": user.email},
        )
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled.")

    token = create_access_token(user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.get("/team", response_model=List[UserOut])
def list_team_users(
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    users = db.scalars(
        select(User).where(User.business_id == current_user.business_id).order_by(User.created_at.asc())
    ).all()
    return [UserOut.model_validate(u) for u in users]


@router.post("/team", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def add_team_user(
    payload: TeamUserCreate,
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    user = User(
        business_id=current_user.business_id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.add(
        AuditLog(
            business_id=current_user.business_id,
            actor_type="user",
            actor_id=current_user.id,
            action="team_member_added",
            details_json={"email": user.email, "role": user.role},
        )
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
