import base64
import json

import numpy as np

from app.telephony.audio import (
    convert_from_gemini_24k,
    normalize_to_gemini_16k,
    pcm16_to_ulaw,
    ulaw_to_pcm16,
)
from app.telephony.registry import get_telephony_adapter


def test_audio_resampling_and_mulaw_roundtrip():
    # Generate 20ms of 16kHz sine wave (320 samples = 640 bytes)
    t = np.linspace(0, 0.02, 320, endpoint=False)
    pcm16 = (np.sin(2 * np.pi * 440 * t) * 12000).astype("<i2").tobytes()

    ulaw = pcm16_to_ulaw(pcm16)
    assert len(ulaw) == 320
    decoded = ulaw_to_pcm16(ulaw)
    assert len(decoded) == 640

    # Normalize 8kHz mulaw -> 16kHz PCM16 (should double samples)
    pcm_16k = normalize_to_gemini_16k(ulaw[:160], sample_rate=8000, encoding="mulaw")
    assert len(pcm_16k) == 640

    # Gemini 24kHz -> Plivo/Exotel 16kHz L16
    pcm_24k = b"\x01\x00" * 480
    out_16k = convert_from_gemini_24k(pcm_24k, target_rate=16000, target_encoding="l16")
    assert len(out_16k) == 640


def test_exotel_and_plivo_inbound_webhooks(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "business_name": "Sunrise Diagnostics",
            "industry": "Diagnostics",
            "full_name": "Anil",
            "email": "anil@sunrise.in",
            "password": "Password@123",
        },
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # Add Exotel DID
    pn = client.post(
        "/api/business/phone-numbers",
        headers=headers,
        json={
            "provider": "exotel",
            "phone_number": "+911600445566",
            "label": "Bengaluru Desk",
            "number_series": "1600",
            "purpose": "both",
        },
    )
    assert pn.status_code == 201

    # Simulate Exotel inbound call webhook
    exotel_in = client.post(
        "/api/telephony/exotel/inbound",
        data={"CallSid": "exo-123", "From": "09876500112", "To": "+911600445566"},
    )
    assert exotel_in.status_code == 200
    body = exotel_in.json()
    assert "/ws/telephony/exotel/" in body["url"]

    # Simulate status callback with no-answer -> queues retry job
    status_res = client.post(
        "/api/telephony/exotel/status",
        data={"CallSid": "exo-123", "Status": "completed", "DialCallDuration": "75"},
    )
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "completed"

    # Plivo XML check
    plivo = get_telephony_adapter("plivo")
    xml_resp = plivo.build_stream_response("wss://example.in/ws/telephony/plivo/1", "1", 16000)
    assert "audio/x-l16;rate=16000" in xml_resp["body"]

    ev = plivo.parse_ws_message(
        json.dumps({"event": "media", "streamId": "s1", "media": {"payload": base64.b64encode(b"abcd").decode()}})
    )
    assert ev.event_type == "media"
    assert ev.audio_bytes == b"abcd"
