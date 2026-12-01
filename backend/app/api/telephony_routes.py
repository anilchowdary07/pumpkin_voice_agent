from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, Response, WebSocket
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, BackgroundJob, Business, Call, Customer, PhoneNumber
from app.telephony.registry import get_telephony_adapter
from app.voice_engine.bridge import CallAudioBridge
from app.workers.compliance import normalize_indian_phone

router = APIRouter(tags=["telephony"])


async def _extract_webhook_payload(request: Request) -> Dict[str, Any]:
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        return await request.json()
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        return dict(form)
    return dict(request.query_params)


@router.api_route("/api/telephony/{provider}/inbound", methods=["GET", "POST"])
async def handle_inbound_call(provider: str, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    adapter = get_telephony_adapter(provider)
    payload = await _extract_webhook_payload(request)
    info = adapter.parse_inbound_webhook(payload)

    # Resolve business by called India DID
    business = None
    normalized_to = info.to_number
    try:
        normalized_to = normalize_indian_phone(info.to_number, allow_service_series=True)
    except ValueError:
        pass

    phone_row = db.scalar(
        select(PhoneNumber).where(
            PhoneNumber.phone_number == normalized_to,
            PhoneNumber.is_active.is_(True),
        )
    )
    if phone_row:
        business = db.get(Business, phone_row.business_id)
    if not business:
        # Fallback if a single business exists in local single-tenant testing
        businesses = db.scalars(select(Business).limit(2)).all()
        if len(businesses) == 1:
            business = businesses[0]

    if not business:
        raise HTTPException(status_code=404, detail=f"No business configured for inbound number {info.to_number}.")

    normalized_from = info.from_number
    try:
        normalized_from = normalize_indian_phone(info.from_number)
    except ValueError:
        pass

    customer = db.scalar(
        select(Customer).where(
            Customer.business_id == business.id,
            Customer.phone_e164 == normalized_from,
        )
    )

    call = Call(
        business_id=business.id,
        customer_id=customer.id if customer else None,
        direction="inbound",
        call_purpose="customer_support",
        call_category="service",
        provider=adapter.provider_name,
        provider_call_sid=info.provider_call_sid,
        from_number=normalized_from,
        to_number=normalized_to,
        status="ringing",
        started_at=datetime.now(timezone.utc),
        recording_saved=business.recording_enabled,
    )
    db.add(call)
    db.flush()
    db.add(
        AuditLog(
            business_id=business.id,
            call_id=call.id,
            actor_type="carrier",
            actor_id=adapter.provider_name,
            action="inbound_call_received",
            details_json={"from": normalized_from, "to": normalized_to, "sid": info.provider_call_sid},
        )
    )
    db.commit()

    ws_url = f"{settings.public_ws_base_url}/ws/telephony/{adapter.provider_name}/{call.id}"
    stream_resp = adapter.build_stream_response(ws_url=ws_url, call_id=call.id, sample_rate=adapter.default_sample_rate)
    return Response(content=stream_resp["body"], media_type=stream_resp["content_type"])


@router.api_route("/api/telephony/{provider}/outbound/answer/{call_id}", methods=["GET", "POST"])
async def handle_outbound_answer(provider: str, call_id: str, db: Session = Depends(get_db)):
    settings = get_settings()
    adapter = get_telephony_adapter(provider)
    call = db.get(Call, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Outbound call not found.")

    ws_url = f"{settings.public_ws_base_url}/ws/telephony/{adapter.provider_name}/{call.id}"
    stream_resp = adapter.build_stream_response(ws_url=ws_url, call_id=call.id, sample_rate=adapter.default_sample_rate)
    return Response(content=stream_resp["body"], media_type=stream_resp["content_type"])


@router.post("/api/telephony/{provider}/status")
async def handle_status_callback(provider: str, request: Request, db: Session = Depends(get_db)):
    adapter = get_telephony_adapter(provider)
    payload = await _extract_webhook_payload(request)
    info = adapter.parse_status_webhook(payload)

    call_id_hint = str(payload.get("CustomField") or payload.get("call_id") or "")
    call = None
    if call_id_hint:
        call = db.get(Call, call_id_hint)
    if not call and info.provider_call_sid:
        call = db.scalar(select(Call).where(Call.provider_call_sid == info.provider_call_sid))

    if not call:
        return {"ok": True, "ignored": True}

    if call.status not in {"completed", "escalated"}:
        call.status = info.normalized_status
    if info.duration_seconds > 0 and call.duration_seconds == 0:
        call.duration_seconds = info.duration_seconds
    if info.normalized_status in {"completed", "busy", "no_answer", "failed"} and not call.ended_at:
        call.ended_at = datetime.now(timezone.utc)

    # Schedule bounded automatic retry for unanswered/busy outbound calls (attempt < 2)
    if (
        call.direction == "outbound"
        and info.normalized_status in {"busy", "no_answer", "failed"}
        and call.attempt_number < 2
    ):
        db.add(
            BackgroundJob(
                business_id=call.business_id,
                job_type="retry_outbound_call",
                payload_json={"parent_call_id": call.id},
                status="pending",
                run_after=datetime.now(timezone.utc) + timedelta(minutes=15),
            )
        )

    db.add(
        AuditLog(
            business_id=call.business_id,
            call_id=call.id,
            actor_type="carrier",
            actor_id=adapter.provider_name,
            action="call_status_webhook",
            details_json={"status": info.normalized_status, "duration": info.duration_seconds},
        )
    )
    db.commit()
    return {"ok": True, "call_id": call.id, "status": call.status}


@router.websocket("/ws/telephony/{provider}/{call_id}")
async def telephony_media_websocket(
    websocket: WebSocket,
    provider: str,
    call_id: str,
    db: Session = Depends(get_db),
):
    call = db.get(Call, call_id)
    if not call:
        await websocket.close(code=1008, reason="Call not found")
        return
    adapter = get_telephony_adapter(provider)
    bridge = CallAudioBridge(websocket=websocket, adapter=adapter, db=db, call=call)
    await bridge.run()
