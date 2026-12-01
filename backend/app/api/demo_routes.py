from datetime import datetime, timedelta, timezone
from typing import Dict

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth import require_roles
from app.database import get_db
from app.models import (
    Business,
    BusinessAIConfig,
    Call,
    Customer,
    FeedbackAnalysis,
    TranscriptTurn,
    User,
)

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/load")
def load_india_demo_data(
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    """
    Explicitly load clearly labeled [DEMO] Indian business data for UI exploration.
    Every inserted customer, call, and feedback record has `is_demo=True`.
    """
    existing = db.scalar(
        select(Call).where(Call.business_id == current_user.business_id, Call.is_demo.is_(True))
    )
    if existing:
        return {"status": "already_loaded", "message": "Demo dataset is already active for this workspace."}

    business = db.get(Business, current_user.business_id)
    if business and not business.description:
        business.description = "Multi-specialty dental & diagnostics clinic in Bengaluru offering consultations, X-rays, and preventive checkups."
        business.services_json = [
            {"name": "General Dental Consultation", "price_inr": 500, "duration_min": 20},
            {"name": "Scaling & Polishing", "price_inr": 1500, "duration_min": 45},
            {"name": "Digital X-Ray", "price_inr": 400, "duration_min": 15},
        ]
        business.faqs_json = [
            {"q": "What are your clinic timings?", "a": "Monday to Saturday, 9:30 AM to 7:30 PM IST."},
            {"q": "Do you accept UPI?", "a": "Yes, UPI, cards, and cash are accepted."},
        ]

    ai_cfg = db.scalar(
        select(BusinessAIConfig).where(BusinessAIConfig.business_id == current_user.business_id)
    )
    if ai_cfg:
        ai_cfg.supported_languages_json = ["en-IN", "hi-IN", "kn-IN"]
        ai_cfg.code_switching_mode = "hinglish_friendly"

    now = datetime.now(timezone.utc)
    demo_customers = [
        Customer(
            business_id=current_user.business_id,
            full_name="[DEMO] Aarav Sharma",
            phone_e164="+919876543210",
            email="aarav.demo@example.in",
            preferred_language="hi-IN",
            city="Bengaluru",
            consent_status="opted_in",
            consent_source="demo_seed",
            consent_updated_at=now - timedelta(days=5),
            dnd_status="non_dnd",
            is_demo=True,
        ),
        Customer(
            business_id=current_user.business_id,
            full_name="[DEMO] Priya Nair",
            phone_e164="+919820112233",
            email="priya.demo@example.in",
            preferred_language="en-IN",
            city="Mumbai",
            consent_status="opted_in",
            consent_source="demo_seed",
            consent_updated_at=now - timedelta(days=3),
            dnd_status="registered_dnd",
            followup_status="pending",
            is_demo=True,
        ),
        Customer(
            business_id=current_user.business_id,
            full_name="[DEMO] Karthik Reddy",
            phone_e164="+919900112244",
            preferred_language="te-IN",
            city="Hyderabad",
            consent_status="opted_out",
            consent_source="demo_seed",
            consent_updated_at=now - timedelta(days=1),
            dnd_status="registered_dnd",
            is_demo=True,
        ),
    ]
    for c in demo_customers:
        # Avoid phone collision if real customer already exists
        conflict = db.scalar(
            select(Customer).where(
                Customer.business_id == current_user.business_id,
                Customer.phone_e164 == c.phone_e164,
            )
        )
        if not conflict:
            db.add(c)
    db.flush()

    c_aarav = db.scalar(
        select(Customer).where(
            Customer.business_id == current_user.business_id,
            Customer.phone_e164 == "+919876543210",
        )
    )
    c_priya = db.scalar(
        select(Customer).where(
            Customer.business_id == current_user.business_id,
            Customer.phone_e164 == "+919820112233",
        )
    )

    call1 = Call(
        business_id=current_user.business_id,
        customer_id=c_aarav.id if c_aarav else None,
        direction="outbound",
        call_purpose="feedback",
        call_category="service",
        provider="exotel",
        from_number="+911600123456",
        to_number="+919876543210",
        status="completed",
        started_at=now - timedelta(hours=5),
        answered_at=now - timedelta(hours=5),
        ended_at=now - timedelta(hours=5) + timedelta(seconds=142),
        duration_seconds=142,
        recording_saved=True,
        human_followup_status="open",
        summary_short="[DEMO] Customer was satisfied with the dental service but unhappy with the 40-minute waiting period.",
        estimated_ai_cost_inr=4.85,
        estimated_telecom_cost_inr=1.07,
        total_cost_inr=5.92,
        is_demo=True,
        created_at=now - timedelta(hours=5),
    )
    call2 = Call(
        business_id=current_user.business_id,
        customer_id=c_priya.id if c_priya else None,
        direction="inbound",
        call_purpose="customer_support",
        call_category="service",
        provider="exotel",
        from_number="+919820112233",
        to_number="+911600123456",
        status="escalated",
        started_at=now - timedelta(hours=2),
        answered_at=now - timedelta(hours=2),
        ended_at=now - timedelta(hours=2) + timedelta(seconds=98),
        duration_seconds=98,
        recording_saved=True,
        escalation_requested=True,
        escalation_reason="[HIGH] Caller requested billing receipt correction from clinic manager",
        human_followup_status="open",
        summary_short="[DEMO] Inbound billing receipt enquiry escalated to clinic manager.",
        estimated_ai_cost_inr=3.35,
        estimated_telecom_cost_inr=0.74,
        total_cost_inr=4.09,
        is_demo=True,
        created_at=now - timedelta(hours=2),
    )
    db.add_all([call1, call2])
    db.flush()

    db.add_all(
        [
            TranscriptTurn(
                call_id=call1.id,
                business_id=current_user.business_id,
                speaker="agent",
                text="Namaste Aarav ji, I am calling for quick feedback on your visit yesterday. How was your experience?",
                timestamp_ms=1200,
            ),
            TranscriptTurn(
                call_id=call1.id,
                business_id=current_user.business_id,
                speaker="caller",
                text="The service was good and the doctor explained everything well, but I had to wait for almost 40 minutes.",
                timestamp_ms=6500,
            ),
            TranscriptTurn(
                call_id=call2.id,
                business_id=current_user.business_id,
                speaker="caller",
                text="Hi, my GST invoice amount looks wrong. Can a manager call me back today?",
                timestamp_ms=3000,
            ),
        ]
    )

    db.add_all(
        [
            FeedbackAnalysis(
                call_id=call1.id,
                business_id=current_user.business_id,
                customer_id=c_aarav.id if c_aarav else None,
                sentiment="mixed",
                sentiment_score=0.1,
                short_summary="[DEMO] Customer was satisfied with the service quality but unhappy with the 40-minute waiting period.",
                liked_json=["Service quality", "Doctor explanation"],
                disliked_json=["40-minute waiting time"],
                main_complaint="Long waiting time (40 minutes)",
                suggestions_json=["Reduce waiting time", "Send live queue delay SMS/WhatsApp"],
                topics_json=["Service quality", "Waiting time", "Appointment scheduling"],
                urgency_level="medium",
                needs_human_followup=True,
                recommended_action="Send apology note and tighten afternoon slot spacing",
                analyzed_by_model="demo-seed",
                is_demo=True,
            ),
            FeedbackAnalysis(
                call_id=call2.id,
                business_id=current_user.business_id,
                customer_id=c_priya.id if c_priya else None,
                sentiment="negative",
                sentiment_score=-0.5,
                short_summary="[DEMO] Caller reported an incorrect GST invoice amount and requested manager callback.",
                liked_json=[],
                disliked_json=["GST billing discrepancy"],
                main_complaint="Incorrect GST invoice amount",
                suggestions_json=["Double-check invoice totals before dispatch"],
                topics_json=["Billing", "GST Invoice", "Human Escalation"],
                urgency_level="high",
                needs_human_followup=True,
                recommended_action="Billing manager to call Priya Nair and issue revised GST invoice",
                analyzed_by_model="demo-seed",
                is_demo=True,
            ),
        ]
    )
    db.commit()
    return {"status": "loaded", "message": "Clearly labeled [DEMO] India dataset loaded."}


@router.delete("/clear")
def clear_demo_data(
    current_user: User = Depends(require_roles(["owner", "admin"])),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    db.execute(
        delete(FeedbackAnalysis).where(
            FeedbackAnalysis.business_id == current_user.business_id,
            FeedbackAnalysis.is_demo.is_(True),
        )
    )
    db.execute(
        delete(Call).where(
            Call.business_id == current_user.business_id,
            Call.is_demo.is_(True),
        )
    )
    db.execute(
        delete(Customer).where(
            Customer.business_id == current_user.business_id,
            Customer.is_demo.is_(True),
        )
    )
    db.commit()
    return {"status": "cleared", "message": "Demo data removed."}
