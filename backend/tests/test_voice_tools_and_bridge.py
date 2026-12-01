from app.models import Business, BusinessAIConfig, Call, Customer
from app.voice_engine.prompt_builder import build_system_instruction
from app.voice_engine.tools import DeterministicToolExecutor


def test_deterministic_tool_executor_and_prompt(db_session):
    biz = Business(
        name="Veda Ayurveda Clinic",
        industry="Healthcare",
        description="Ayurvedic wellness clinic in Kochi",
        services_json=[{"name": "Consultation", "price_inr": 600}],
        faqs_json=[{"q": "Parking?", "a": "Free basement parking available."}],
    )
    db_session.add(biz)
    db_session.flush()

    ai_cfg = BusinessAIConfig(
        business_id=biz.id,
        agent_name="Kavya",
        primary_language="en-IN",
        supported_languages_json=["en-IN", "ml-IN", "hi-IN"],
        allowed_actions_json=["lookup_business_info", "escalate_to_human"],
    )
    db_session.add(ai_cfg)

    cust = Customer(
        business_id=biz.id,
        full_name="Suresh Menon",
        phone_e164="+919847011223",
        consent_status="opted_in",
    )
    db_session.add(cust)
    db_session.flush()

    call = Call(
        business_id=biz.id,
        customer_id=cust.id,
        direction="inbound",
        call_purpose="enquiry",
        from_number="+919847011223",
        to_number="+911600112233",
    )
    db_session.add(call)
    db_session.commit()

    prompt = build_system_instruction(biz, ai_cfg, call, cust)
    assert "Veda Ayurveda Clinic" in prompt
    assert "NEVER invent prices" in prompt

    executor = DeterministicToolExecutor(db_session, biz, ai_cfg, call)

    # Allowed lookup
    res_lookup = executor.execute("lookup_business_info", {"query": "Consultation"})
    assert res_lookup["confirmed"] is True
    assert res_lookup["matching_services"][0]["price_inr"] == 600

    # Disabled tool is deterministically denied
    res_denied = executor.execute("schedule_callback_request", {"reason": "test"})
    assert res_denied["confirmed"] is False

    # Escalation updates call state
    res_esc = executor.execute("escalate_to_human", {"reason": "Billing dispute", "urgency": "high"})
    assert res_esc["confirmed"] is True
    assert call.escalation_requested is True
    assert call.status == "escalated"

    # Voice opt-out immediately updates consent_status
    res_opt = executor.execute("record_customer_opt_out", {"reason": "Do not call"})
    assert res_opt["confirmed"] is True
    db_session.refresh(cust)
    assert cust.consent_status == "opted_out"


def test_websocket_bridge_lifecycle_with_mocked_gemini(client, db_session, monkeypatch):
    import base64
    import json
    from sqlalchemy import select
    from app.models import BackgroundJob, TranscriptTurn
    from app.voice_engine import bridge as bridge_mod

    biz = Business(name="Bridge Clinic", industry="Healthcare")
    db_session.add(biz)
    db_session.flush()
    db_session.add(BusinessAIConfig(business_id=biz.id, agent_name="Dia"))
    call = Call(
        business_id=biz.id,
        direction="inbound",
        provider="exotel",
        from_number="+919876543210",
        to_number="+911600112233",
        status="ringing",
        recording_saved=True,
    )
    db_session.add(call)
    db_session.commit()

    class FakeGeminiLiveSession:
        def __init__(self, **kwargs):
            self.on_audio_24k = kwargs["on_audio_24k"]
            self.on_interrupted = kwargs["on_interrupted"]
            self.on_transcript = kwargs["on_transcript"]
            self.on_usage = kwargs["on_usage"]
            self.received_audio_chunks = 0

        async def run(self, initial_prompt: str):
            import asyncio

            await self.on_transcript("agent", "Namaste! How can I help you?")
            await self.on_audio_24k(b"\x01\x00" * 480)
            await self.on_interrupted()
            await self.on_transcript("caller", "What are your clinic hours?")
            if self.on_usage:
                self.on_usage(120, 80)
            await asyncio.sleep(0.2)

        async def send_audio_16k(self, pcm_16k_bytes: bytes):
            self.received_audio_chunks += 1

        async def send_text(self, text: str):
            pass

        async def close(self):
            pass

    monkeypatch.setattr(bridge_mod, "GeminiLiveSession", FakeGeminiLiveSession)

    with client.websocket_connect(f"/ws/telephony/exotel/{call.id}") as ws:
        ws.send_text(
            json.dumps(
                {
                    "event": "start",
                    "stream_sid": "stream-in-1",
                    "start": {"call_sid": "exo-1", "media_format": {"sample_rate": 16000, "encoding": "l16"}},
                }
            )
        )
        ws.send_text(
            json.dumps(
                {
                    "event": "media",
                    "stream_sid": "stream-in-1",
                    "media": {"payload": base64.b64encode(b"\x02\x00" * 160).decode()},
                }
            )
        )
        msg_audio = json.loads(ws.receive_text())
        assert msg_audio["event"] == "media"
        msg_clear = json.loads(ws.receive_text())
        assert msg_clear["event"] == "clear"
        ws.send_text(json.dumps({"event": "stop", "stream_sid": "stream-in-1"}))

    db_session.expire_all()
    updated_call = db_session.get(Call, call.id)
    assert updated_call.status == "completed"
    assert updated_call.total_cost_inr > 0

    turns = db_session.scalars(select(TranscriptTurn).where(TranscriptTurn.call_id == call.id)).all()
    assert len(turns) == 2

    jobs = db_session.scalars(
        select(BackgroundJob).where(BackgroundJob.business_id == biz.id, BackgroundJob.job_type == "analyze_call")
    ).all()
    assert len(jobs) == 1
