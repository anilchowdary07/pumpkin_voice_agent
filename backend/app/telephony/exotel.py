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


def _map_exotel_status(raw_status: str) -> str:
    s = (raw_status or "").strip().lower()
    mapping = {
        "queued": "initiated",
        "initiated": "initiated",
        "ringing": "ringing",
        "in-progress": "in_progress",
        "answered": "in_progress",
        "completed": "completed",
        "busy": "busy",
        "no-answer": "no_answer",
        "failed": "failed",
        "canceled": "failed",
        "cancelled": "failed",
    }
    return mapping.get(s, "in_progress")


class ExotelAdapter(TelephonyAdapter):
    """Exotel India AgentStream / Voicebot Applet bidirectional WebSocket adapter."""

    provider_name = "exotel"
    default_sample_rate = 16000
    default_encoding = "l16"

    def parse_inbound_webhook(self, data: Dict[str, Any]) -> InboundWebhookInfo:
        return InboundWebhookInfo(
            provider_call_sid=str(data.get("CallSid") or data.get("call_sid") or ""),
            from_number=str(data.get("From") or data.get("CallFrom") or ""),
            to_number=str(data.get("To") or data.get("CallTo") or data.get("ExoPhone") or ""),
            raw=data,
        )

    def parse_status_webhook(self, data: Dict[str, Any]) -> StatusWebhookInfo:
        dur_raw = data.get("DialCallDuration") or data.get("Duration") or data.get("ConversationDuration") or 0
        try:
            duration = int(float(dur_raw))
        except (TypeError, ValueError):
            duration = 0
        return StatusWebhookInfo(
            provider_call_sid=str(data.get("CallSid") or data.get("call_sid") or ""),
            normalized_status=_map_exotel_status(str(data.get("Status") or data.get("CallStatus") or "")),
            duration_seconds=duration,
            raw=data,
        )

    def build_stream_response(self, ws_url: str, call_id: str, sample_rate: int = 16000) -> Dict[str, Any]:
        # Exotel Voicebot Applet / Dynamic URL JSON response pointing to wss:// AgentStream endpoint
        return {
            "content_type": "application/json",
            "body": json.dumps(
                {
                    "url": ws_url,
                    "sample_rate": sample_rate,
                    "custom_parameters": {"call_id": call_id},
                }
            ),
        }

    def parse_ws_message(self, raw_text: str) -> MediaEvent:
        msg = json.loads(raw_text)
        ev = str(msg.get("event") or "").lower()
        stream_sid = str(msg.get("stream_sid") or msg.get("streamSid") or "")
        if ev == "connected":
            return MediaEvent(event_type="connected", stream_sid=stream_sid)
        if ev == "start":
            start = msg.get("start") or {}
            media_fmt = start.get("media_format") or {}
            sr = int(media_fmt.get("sample_rate") or 16000)
            enc = str(media_fmt.get("encoding") or "l16").lower()
            return MediaEvent(
                event_type="start",
                stream_sid=stream_sid or str(start.get("stream_sid") or ""),
                call_sid=str(start.get("call_sid") or ""),
                sample_rate=sr,
                encoding="l16" if "slin" in enc or "l16" in enc or "pcm" in enc else enc,
            )
        if ev == "media":
            media = msg.get("media") or {}
            payload = media.get("payload") or ""
            audio = base64.b64decode(payload) if payload else b""
            return MediaEvent(event_type="media", stream_sid=stream_sid, audio_bytes=audio)
        if ev == "dtmf":
            dtmf = msg.get("dtmf") or {}
            return MediaEvent(event_type="dtmf", stream_sid=stream_sid, dtmf_digit=str(dtmf.get("digit") or ""))
        if ev == "stop":
            return MediaEvent(event_type="stop", stream_sid=stream_sid)
        if ev == "mark":
            return MediaEvent(event_type="mark", stream_sid=stream_sid)
        return MediaEvent(event_type="unknown", stream_sid=stream_sid)

    def format_ws_media(self, audio_b64: str, stream_sid: str, sample_rate: int = 16000) -> str:
        return json.dumps(
            {
                "event": "media",
                "stream_sid": stream_sid,
                "media": {"payload": audio_b64},
            }
        )

    def format_ws_clear(self, stream_sid: str) -> str:
        return json.dumps({"event": "clear", "stream_sid": stream_sid})

    async def initiate_outbound_call(
        self,
        from_number: str,
        to_number: str,
        answer_url: str,
        status_callback_url: str,
        call_id: str,
    ) -> str:
        settings = get_settings()
        if not settings.exotel_account_sid or not settings.exotel_api_key or not settings.exotel_api_token:
            raise RuntimeError(
                "Exotel credentials (EXOTEL_ACCOUNT_SID, EXOTEL_API_KEY, EXOTEL_API_TOKEN) are not configured."
            )

        url = (
            f"https://{settings.exotel_api_key}:{settings.exotel_api_token}"
            f"@{settings.exotel_subdomain}/v1/Accounts/{settings.exotel_account_sid}/Calls/connect.json"
        )
        form = {
            "From": to_number,
            "CallerId": from_number or settings.exotel_caller_id,
            "Url": answer_url,
            "StatusCallback": status_callback_url,
            "CustomField": call_id,
            "CallType": "trans",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, data=form)
            resp.raise_for_status()
            data = resp.json()
        return str((data.get("Call") or {}).get("Sid") or f"exotel-{call_id}")
