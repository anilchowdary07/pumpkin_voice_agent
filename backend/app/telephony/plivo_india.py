import base64
import json
from typing import Any, Dict
from xml.sax.saxutils import escape

import httpx

from app.config import get_settings
from app.telephony.base import (
    InboundWebhookInfo,
    MediaEvent,
    StatusWebhookInfo,
    TelephonyAdapter,
)


def _map_plivo_status(raw_status: str) -> str:
    s = (raw_status or "").strip().lower()
    mapping = {
        "ringing": "ringing",
        "in-progress": "in_progress",
        "answer": "in_progress",
        "completed": "completed",
        "busy": "busy",
        "no-answer": "no_answer",
        "timeout": "no_answer",
        "failed": "failed",
        "cancel": "failed",
    }
    return mapping.get(s, "in_progress")


class PlivoIndiaAdapter(TelephonyAdapter):
    """Plivo India Data Region (Mumbai) bidirectional 16kHz L16 WebSocket adapter."""

    provider_name = "plivo"
    default_sample_rate = 16000
    default_encoding = "l16"

    def parse_inbound_webhook(self, data: Dict[str, Any]) -> InboundWebhookInfo:
        return InboundWebhookInfo(
            provider_call_sid=str(data.get("CallUUID") or ""),
            from_number=str(data.get("From") or ""),
            to_number=str(data.get("To") or ""),
            raw=data,
        )

    def parse_status_webhook(self, data: Dict[str, Any]) -> StatusWebhookInfo:
        dur_raw = data.get("Duration") or data.get("BillDuration") or 0
        try:
            duration = int(float(dur_raw))
        except (TypeError, ValueError):
            duration = 0
        return StatusWebhookInfo(
            provider_call_sid=str(data.get("CallUUID") or ""),
            normalized_status=_map_plivo_status(str(data.get("CallStatus") or data.get("Event") or "")),
            duration_seconds=duration,
            raw=data,
        )

    def build_stream_response(self, ws_url: str, call_id: str, sample_rate: int = 16000) -> Dict[str, Any]:
        xml_body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            f'<Stream bidirectional="true" keepCallAlive="true" '
            f'contentType="audio/x-l16;rate={sample_rate}">{escape(ws_url)}</Stream>'
            "</Response>"
        )
        return {"content_type": "application/xml", "body": xml_body}

    def parse_ws_message(self, raw_text: str) -> MediaEvent:
        msg = json.loads(raw_text)
        ev = str(msg.get("event") or "").lower()
        stream_id = str(msg.get("streamId") or msg.get("stream_sid") or "")
        if ev == "start":
            start = msg.get("start") or {}
            fmt = start.get("mediaFormat") or {}
            sr = int(fmt.get("sampleRate") or 16000)
            return MediaEvent(
                event_type="start",
                stream_sid=stream_id or str(start.get("streamId") or ""),
                call_sid=str(start.get("callId") or ""),
                sample_rate=sr,
                encoding="l16",
            )
        if ev == "media":
            media = msg.get("media") or {}
            payload = media.get("payload") or ""
            audio = base64.b64decode(payload) if payload else b""
            return MediaEvent(event_type="media", stream_sid=stream_id, audio_bytes=audio)
        if ev == "dtmf":
            dtmf = msg.get("dtmf") or {}
            return MediaEvent(event_type="dtmf", stream_sid=stream_id, dtmf_digit=str(dtmf.get("digit") or ""))
        if ev == "stop":
            return MediaEvent(event_type="stop", stream_sid=stream_id)
        if ev == "playedstream":
            return MediaEvent(event_type="mark", stream_sid=stream_id)
        return MediaEvent(event_type="unknown", stream_sid=stream_id)

    def format_ws_media(self, audio_b64: str, stream_sid: str, sample_rate: int = 16000) -> str:
        return json.dumps(
            {
                "event": "playAudio",
                "media": {
                    "contentType": "audio/x-l16",
                    "sampleRate": str(sample_rate),
                    "payload": audio_b64,
                },
            }
        )

    def format_ws_clear(self, stream_sid: str) -> str:
        return json.dumps({"event": "clearAudio", "streamId": stream_sid})

    async def initiate_outbound_call(
        self,
        from_number: str,
        to_number: str,
        answer_url: str,
        status_callback_url: str,
        call_id: str,
    ) -> str:
        settings = get_settings()
        if not settings.plivo_auth_id or not settings.plivo_auth_token:
            raise RuntimeError("Plivo credentials (PLIVO_AUTH_ID, PLIVO_AUTH_TOKEN) are not configured.")

        url = f"https://api.plivo.com/v1/Account/{settings.plivo_auth_id}/Call/"
        payload = {
            "from": from_number or settings.plivo_caller_id,
            "to": to_number,
            "answer_url": answer_url,
            "answer_method": "POST",
            "hangup_url": status_callback_url,
            "hangup_method": "POST",
            "ring_url": status_callback_url,
            "ring_method": "POST",
            "machine_detection": "true",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, json=payload, auth=(settings.plivo_auth_id, settings.plivo_auth_token))
            resp.raise_for_status()
            data = resp.json()
        return str(data.get("request_uuid") or f"plivo-{call_id}")
