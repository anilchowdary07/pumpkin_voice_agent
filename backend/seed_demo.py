"""Idempotent helper to seed a clearly labeled [DEMO] Indian business workspace and login credentials."""

from sqlalchemy import select

from app.api.demo_routes import load_india_demo_data
from app.auth import hash_password
from app.database import SessionLocal, init_db
from app.models import Business, BusinessAIConfig, PhoneNumber, User

DEMO_EMAIL = "demo@vaanidesk.in"
DEMO_PASSWORD = "Demo@12345"


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if not user:
            biz = Business(
                name="[DEMO] Apollo Dental Bengaluru",
                industry="Healthcare / Dental Clinic",
                description="Multi-specialty dental & diagnostics clinic in Bengaluru offering consultations, X-rays, and preventive checkups.",
            )
            db.add(biz)
            db.flush()

            db.add(BusinessAIConfig(business_id=biz.id, agent_name="Ananya"))
            user = User(
                business_id=biz.id,
                email=DEMO_EMAIL,
                full_name="Ananya Demo Owner",
                password_hash=hash_password(DEMO_PASSWORD),
                role="owner",
            )
            db.add(user)
            db.add(
                PhoneNumber(
                    business_id=biz.id,
                    provider="exotel",
                    phone_number="+911600123456",
                    label="[DEMO] Exotel Bengaluru Line",
                    number_series="1600",
                    purpose="both",
                )
            )
            db.commit()
            db.refresh(user)

        result = load_india_demo_data(current_user=user, db=db)
        print(f"Demo seed status: {result['status']} | Email: {DEMO_EMAIL}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
