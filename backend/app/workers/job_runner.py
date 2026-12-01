import asyncio
from datetime import datetime, timedelta, timezone
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.intelligence.analyzer import analyze_call_feedback
from app.models import AuditLog, BackgroundJob, Business, Call, Customer
from app.telephony.registry import get_telephony_adapter
from app.workers.compliance import check_outbound_eligibility

logger = logging.getLogger(__name__)


async def process_pending_jobs(db: Session) -> int:
    """Process due BackgroundJob entries reliably with retry backoff."""
    now = datetime.now(timezone.utc)
    jobs = db.scalars(
        select(BackgroundJob)
        .where(BackgroundJob.status == "pending", BackgroundJob.run_after <= now)
        .order_by(BackgroundJob.run_after.asc())
        .limit(20)
    ).all()

    processed = 0
    for job in jobs:
        job.status = "running"
        job.attempts += 1
        db.commit()

        try:
            if job.job_type == "outbound_call":
                await _handle_outbound_call_job(db, job.payload_json["call_id"])
            elif job.job_type == "retry_outbound_call":
                await _handle_retry_outbound_job(db, job.payload_json["parent_call_id"])
            elif job.job_type == "analyze_call":
                await analyze_call_feedback(db, job.payload_json["call_id"])
            else:
                raise ValueError(f"Unknown job_type '{job.job_type}'")

            job.status = "completed"
            job.last_error = ""
            db.commit()
            processed += 1
        except Exception as exc:
            logger.warning("BackgroundJob %s (%s) attempt %s failed: %s", job.id, job.job_type, job.attempts, exc)
            job.last_error = str(exc)
            if job.attempts >= job.max_attempts:
                job.status = "dead_letter"
            else:
                job.status = "pending"
                job.run_after = datetime.now(timezone.utc) + timedelta(minutes=2 * job.attempts)
            db.commit()

    return processed


async def _handle_outbound_call_job(db: Session, call_id: str) -> None:
    settings = get_settings()
    call = db.get(Call, call_id)
    if not call or call.status not in {"queued"}:
        return

    business = db.get(Business, call.business_id)
    customer = db.get(Customer, call.customer_id) if call.customer_id else None
    if not business or not customer:
        call.status = "failed"
        call.error_message = "Missing business or customer record."
        db.commit()
        return

    # Re-verify consent/DND/IST window right at dispatch time
    if customer.consent_status != "opted_in":
        call.status = "cancelled"
        call.error_message = f"Cancelled at dispatch: consent is '{customer.consent_status}'."
        db.commit()
        return

    adapter = get_telephony_adapter(call.provider)
    answer_url = f"{settings.public_base_url.rstrip('/')}/api/telephony/{adapter.provider_name}/outbound/answer/{call.id}"
    status_url = f"{settings.public_base_url.rstrip('/')}/api/telephony/{adapter.provider_name}/status"

    try:
        sid = await adapter.initiate_outbound_call(
            from_number=call.from_number,
            to_number=call.to_number,
            answer_url=answer_url,
            status_callback_url=status_url,
            call_id=call.id,
        )
        call.provider_call_sid = sid
        call.status = "initiated"
        call.started_at = datetime.now(timezone.utc)
        db.add(
            AuditLog(
                business_id=business.id,
                call_id=call.id,
                actor_type="system",
                actor_id="job_runner",
                action="outbound_call_dispatched",
                details_json={"provider": adapter.provider_name, "sid": sid},
            )
        )
        db.commit()
    except Exception as exc:
        call.status = "failed"
        call.error_message = str(exc)
        db.add(
            AuditLog(
                business_id=business.id,
                call_id=call.id,
                actor_type="system",
                actor_id="job_runner",
                action="outbound_call_failed",
                details_json={"error": str(exc)},
                status="failed",
            )
        )
        db.commit()
        raise


async def _handle_retry_outbound_job(db: Session, parent_call_id: str) -> None:
    parent = db.get(Call, parent_call_id)
    if not parent or not parent.customer_id:
        return
    business = db.get(Business, parent.business_id)
    customer = db.get(Customer, parent.customer_id)
    if not business or not customer:
        return

    eligibility = check_outbound_eligibility(
        db=db,
        business=business,
        customer=customer,
        call_category=parent.call_category,
    )
    if not eligibility.eligible:
        return

    retry_call = Call(
        business_id=business.id,
        customer_id=customer.id,
        campaign_id=parent.campaign_id,
        direction="outbound",
        call_purpose=parent.call_purpose,
        call_category=parent.call_category,
        custom_instructions=parent.custom_instructions,
        provider=parent.provider,
        from_number=parent.from_number,
        to_number=parent.to_number,
        status="queued",
        attempt_number=parent.attempt_number + 1,
        parent_call_id=parent.id,
        recording_saved=business.recording_enabled,
    )
    db.add(retry_call)
    db.flush()
    await _handle_outbound_call_job(db, retry_call.id)


async def worker_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        db = SessionLocal()
        try:
            await process_pending_jobs(db)
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
        finally:
            db.close()

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            pass
