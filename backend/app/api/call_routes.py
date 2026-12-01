from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.auth import get_current_user, require_roles
from app.config import get_settings
from app.database import get_db
from app.models import (
    AuditLog,
    BackgroundJob,
    Business,
    Call,
    Campaign,
    Customer,
    FeedbackAnalysis,
    PhoneNumber,
    User,
)
from app.schemas import (
    CallDetailOut,
    CallOut,
    FeedbackAnalysisOut,
    OutboundCallBatchRequest,
    OverviewStatsOut,
    TranscriptTurnOut,
)
from app.workers.compliance import check_outbound_eligibility

router = APIRouter(prefix="/api/calls", tags=["calls"])


def _to_call_out(c: Call) -> CallOut:
    return CallOut(
        id=c.id,
        business_id=c.business_id,
        customer_id=c.customer_id,
        customer_name=c.customer.full_name if c.customer else None,
        customer_phone=c.customer.phone_e164 if c.customer else None,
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


@router.get("/overview", response_model=OverviewStatsOut)
def get_overview_stats(
    include_demo: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Call).where(Call.business_id == current_user.business_id)
    if not include_demo:
        stmt = stmt.where(Call.is_demo.is_(False))
    calls = db.scalars(stmt).all()

    fb_stmt = select(FeedbackAnalysis).where(FeedbackAnalysis.business_id == current_user.business_id)
    if not include_demo:
        fb_stmt = fb_stmt.where(FeedbackAnalysis.is_demo.is_(False))
    feedbacks = db.scalars(fb_stmt).all()

    inbound = sum(1 for c in calls if c.direction == "inbound")
    outbound = sum(1 for c in calls if c.direction == "outbound")
    completed = sum(1 for c in calls if c.status in {"completed", "escalated"})
    missed = sum(1 for c in calls if c.status in {"missed", "no_answer", "busy"})
    failed = sum(1 for c in calls if c.status == "failed")
    durations = [c.duration_seconds for c in calls if c.duration_seconds > 0]
    avg_dur = round(sum(durations) / len(durations), 1) if durations else 0.0
    complaints = sum(1 for f in feedbacks if bool((f.main_complaint or "").strip()))
    attention = sum(
        1
        for c in calls
        if c.human_followup_status == "open" or c.escalation_requested
    )
    # Include feedback items needing human follow-up not already counted
    fb_attention_call_ids = {f.call_id for f in feedbacks if f.needs_human_followup}
    call_attention_ids = {c.id for c in calls if c.human_followup_status == "open" or c.escalation_requested}
    total_attention = len(call_attention_ids | fb_attention_call_ids)
    # Subtract resolved
    resolved_ids = {c.id for c in calls if c.human_followup_status == "resolved"}
    total_attention = len((call_attention_ids | fb_attention_call_ids) - resolved_ids)

    total_cost = round(sum(c.total_cost_inr for c in calls), 2)
    has_demo = any(c.is_demo for c in calls)

    return OverviewStatsOut(
        total_inbound_calls=inbound,
        total_outbound_calls=outbound,
        completed_calls=completed,
        missed_calls=missed,
        failed_calls=failed,
        avg_duration_seconds=avg_dur,
        feedback_collected=len(feedbacks),
        complaints_identified=complaints,
        calls_requiring_human_attention=total_attention,
        total_estimated_cost_inr=total_cost,
        has_demo_data=has_demo,
    )


@router.get("", response_model=List[CallOut])
def list_calls(
    direction: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    needs_attention: Optional[bool] = Query(default=None),
    include_demo: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Call)
        .options(selectinload(Call.customer))
        .where(Call.business_id == current_user.business_id)
    )
    if not include_demo:
        stmt = stmt.where(Call.is_demo.is_(False))
    if direction:
        stmt = stmt.where(Call.direction == direction)
    if status_filter:
        stmt = stmt.where(Call.status == status_filter)
    if needs_attention:
        stmt = stmt.where(
            or_(Call.human_followup_status == "open", Call.escalation_requested.is_(True))
        )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Call.from_number.ilike(pattern),
                Call.to_number.ilike(pattern),
                Call.summary_short.ilike(pattern),
                Call.call_purpose.ilike(pattern),
            )
        )
    rows = db.scalars(stmt.order_by(Call.created_at.desc()).limit(200)).all()
    return [_to_call_out(c) for c in rows]


@router.get("/{call_id}", response_model=CallDetailOut)
def get_call_detail(
    call_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    call = db.scalar(
        select(Call)
        .options(
            selectinload(Call.customer),
            selectinload(Call.turns),
            selectinload(Call.feedback),
        )
        .where(Call.id == call_id, Call.business_id == current_user.business_id)
    )
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")

    base = _to_call_out(call).model_dump()
    return CallDetailOut(
        **base,
        custom_instructions=call.custom_instructions,
        gemini_tokens_in=call.gemini_tokens_in,
        gemini_tokens_out=call.gemini_tokens_out,
        turns=[TranscriptTurnOut.model_validate(t) for t in call.turns],
        feedback=FeedbackAnalysisOut.model_validate(call.feedback) if call.feedback else None,
    )


@router.post("/{call_id}/resolve-followup", response_model=CallOut)
def resolve_human_followup(
    call_id: str,
    current_user: User = Depends(require_roles(["owner", "admin", "operator"])),
    db: Session = Depends(get_db),
):
    call = db.scalar(
        select(Call)
        .options(selectinload(Call.customer))
        .where(Call.id == call_id, Call.business_id == current_user.business_id)
    )
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")

    call.human_followup_status = "resolved"
    if call.customer and call.customer.followup_status == "pending":
        call.customer.followup_status = "completed"
    db.add(
        AuditLog(
            business_id=current_user.business_id,
            call_id=call.id,
            actor_type="user",
            actor_id=current_user.id,
            action="human_followup_resolved",
            details_json={},
        )
    )
    db.commit()
    db.refresh(call)
    return _to_call_out(call)


@router.post("/outbound/initiate", status_code=status.HTTP_202_ACCEPTED)
def initiate_outbound_calls(
    payload: OutboundCallBatchRequest,
    current_user: User = Depends(require_roles(["owner", "admin", "operator"])),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Queue compliant outbound calls for eligible Indian customers."""
    settings = get_settings()
    business = db.get(Business, current_user.business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found.")

    provider = payload.provider or settings.default_telephony_provider

    # Find caller ID from configured phone numbers or env defaults
    configured_num = db.scalar(
        select(PhoneNumber).where(
            PhoneNumber.business_id == business.id,
            PhoneNumber.provider == provider,
            PhoneNumber.is_active.is_(True),
        )
    )
    from_number = configured_num.phone_number if configured_num else ""
    if not from_number:
        if provider == "exotel":
            from_number = settings.exotel_caller_id
        elif provider == "plivo":
            from_number = settings.plivo_caller_id
        elif provider == "vobiz":
            from_number = settings.vobiz_caller_id

    campaign = Campaign(
        business_id=business.id,
        name=payload.campaign_name.strip(),
        call_purpose=payload.call_purpose,
        call_category=payload.call_category,
        instructions_override=payload.custom_instructions,
        status="active",
        scheduled_at=payload.scheduled_at,
        created_by_user_id=current_user.id,
    )
    db.add(campaign)
    db.flush()

    run_after = payload.scheduled_at or datetime.now(timezone.utc)
    if run_after.tzinfo is None:
        run_after = run_after.replace(tzinfo=timezone.utc)

    queued_calls: List[Dict[str, str]] = []
    rejected: List[Dict[str, str]] = []

    for cid in payload.customer_ids:
        customer = db.get(Customer, cid)
        if not customer or customer.business_id != business.id:
            rejected.append({"customer_id": cid, "reason": "Customer not found in this business."})
            continue

        eligibility = check_outbound_eligibility(
            db=db,
            business=business,
            customer=customer,
            call_category=payload.call_category,
            scheduled_at=run_after,
            bypass_window_for_scheduling=False,
        )
        if not eligibility.eligible:
            rejected.append(
                {
                    "customer_id": customer.id,
                    "customer_name": customer.full_name,
                    "phone": customer.phone_e164,
                    "reason": eligibility.reason,
                }
            )
            continue

        call = Call(
            business_id=business.id,
            customer_id=customer.id,
            campaign_id=campaign.id,
            direction="outbound",
            call_purpose=payload.call_purpose,
            call_category=payload.call_category,
            custom_instructions=payload.custom_instructions,
            provider=provider,
            from_number=from_number or "UNCONFIGURED",
            to_number=customer.phone_e164,
            status="queued",
            recording_saved=business.recording_enabled,
        )
        db.add(call)
        db.flush()

        db.add(
            BackgroundJob(
                business_id=business.id,
                job_type="outbound_call",
                payload_json={"call_id": call.id},
                status="pending",
                run_after=run_after,
            )
        )
        queued_calls.append(
            {
                "call_id": call.id,
                "customer_id": customer.id,
                "customer_name": customer.full_name,
                "phone": customer.phone_e164,
            }
        )

    db.add(
        AuditLog(
            business_id=business.id,
            actor_type="user",
            actor_id=current_user.id,
            action="outbound_batch_requested",
            details_json={
                "campaign_id": campaign.id,
                "queued": len(queued_calls),
                "rejected": len(rejected),
                "provider": provider,
            },
        )
    )
    db.commit()

    return {
        "campaign_id": campaign.id,
        "queued_count": len(queued_calls),
        "rejected_count": len(rejected),
        "queued": queued_calls,
        "rejected": rejected,
    }
