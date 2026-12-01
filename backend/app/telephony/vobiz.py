import base64
import json
from typing import Any, Dict

import httpx

from app.config import get_settings
from app.telephony.base import (
    InboundWebhookInfo,
    MediaEvent,
    StatusWebhookInfo,
    TelephonyAdapter,
)


class VobizAdapter(TelephonyAdapter):
    """Vobiz India self-serve SIP/WebSocket voice AI adapter."""

    provider_name = "vobiz"
    default_sample_rate = 16000
    default_encoding = "l16"

    def parse_inbound_webhook(self, data: Dict[str, Any]) -> InboundWebhookInfo:
        return InboundWebhookInfo(
            provider_call_sid=str(data.get("call_id") or data.get("CallSid") or ""),
            from_number=str(data.get("from") or data.get("From") or ""),
            to_number=str(data.get("to") or data.get("To") or ""),
            raw=data,
        )

    def parse_status_webhook(self, data: Dict[str, Any]) -> StatusWebhookInfo:
        raw_status = str(data.get("status") or data.get("CallStatus") or "").lower()
        status_map = {
            "ringing": "ringing",
            "answered": "in_progress",
            "in_progress": "in_progress",
            "completed": "completed",
            "busy": "busy",
            "no_answer": "no_answer",
            "failed": "failed",
        }
        return StatusWebhookInfo(
            provider_call_sid=str(data.get("call_id") or data.get("CallSid") or ""),
            normalized_status=status_map.get(raw_status, "in_progress"),
            duration_seconds=int(data.get("duration") or 0),
            raw=data,
        )

    def build_stream_response(self, ws_url: str, call_id: str, sample_rate: int = 16000) -> Dict[str, Any]:
        return {
            "content_type": "application/json",
            "body": json.dumps(
                {
                    "action": "stream",
                    "ws_url": ws_url,
                    "sample_rate": sample_rate,
                    "encoding": "l16",
                    "call_id": call_id,
                }
            ),
        }

    def parse_ws_message(self, raw_text: str) -> MediaEvent:
        msg = json.loads(raw_text)
        ev = str(msg.get("event") or "").lower()
        stream_sid = str(msg.get("stream_id") or msg.get("streamSid") or "")
        if ev == "start":
            return MediaEvent(
                event_type="start",
                stream_sid=stream_sid,
                call_sid=str(msg.get("call_id") or ""),
                sample_rate=int(msg.get("sample_rate") or 16000),
                encoding=str(msg.get("encoding") or "l16").lower(),
            )
        if ev == "media":
            payload = (msg.get("media") or {}).get("payload") or msg.get("payload") or ""
            return MediaEvent(
                event_type="media",
                stream_sid=stream_sid,
                audio_bytes=base64.b64decode(payload) if payload else b"",
            )
        if ev == "stop":
            return MediaEvent(event_type="stop", stream_sid=stream_sid)
        return MediaEvent(event_type="unknown", stream_sid=stream_sid)

    def format_ws_media(self, audio_b64: str, stream_sid: str, sample_rate: int = 16000) -> str:
        return json.dumps(
            {
                "event": "media",
                "stream_id": stream_sid,
                "sample_rate": sample_rate,
                "payload": audio_b64,
            }
        )

    def format_ws_clear(self, stream_sid: str) -> str:
        return json.dumps({"event": "clear", "stream_id": stream_sid})

    async def initiate_outbound_call(
        self,
        from_number: str,
        to_number: str,
        answer_url: str,
        status_callback_url: str,
        call_id: str,
    ) -> str:
        settings = get_settings()
        if not settings.vobiz_api_key or not settings.vobiz_api_secret:
            raise RuntimeError("Vobiz credentials (VOBIZ_API_KEY, VOBIZ_API_SECRET) are not configured.")

        payload = {
            "from": from_number or settings.vobiz_caller_id,
            "to": to_number,
            "answer_url": answer_url,
            "status_callback_url": status_callback_url,
            "metadata": {"call_id": call_id},
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.vobiz.ai/v1/calls",
                json=payload,
                headers={"X-API-Key": settings.vobiz_api_key, "X-API-Secret": settings.vobiz_api_secret},
            )
            resp.raise_for_status()
            data = resp.json()
        return str(data.get("call_id") or f"vobiz-{call_id}")
