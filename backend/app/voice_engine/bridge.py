import asyncio
import base64
from datetime import datetime, timezone
import logging
import time

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import BackgroundJob, Business, BusinessAIConfig, Call, Customer, TranscriptTurn
from app.telephony.audio import convert_from_gemini_24k, normalize_to_gemini_16k
from app.telephony.base import TelephonyAdapter
from app.voice_engine.gemini_live import GeminiLiveSession
from app.voice_engine.prompt_builder import build_system_instruction
from app.voice_engine.tools import DeterministicToolExecutor

logger = logging.getLogger(__name__)


class CallAudioBridge:
    """Bridges a carrier media WebSocket and a GeminiLiveSession for a single active phone call."""

    def __init__(self, websocket: WebSocket, adapter: TelephonyAdapter, db: Session, call: Call):
        self.ws = websocket
        self.adapter = adapter
        self.db = db
        self.call = call
        self.settings = get_settings()

        self.business = db.get(Business, call.business_id)
        self.ai_config = (
            self.business.ai_config if self.business and self.business.ai_config else BusinessAIConfig(business_id=call.business_id)
        )
        self.customer = db.get(Customer, call.customer_id) if call.customer_id else None

        self.stream_sid = ""
        self.carrier_sample_rate = adapter.default_sample_rate
        self.carrier_encoding = adapter.default_encoding
        self.call_start_monotonic = time.monotonic()
        self.last_caller_audio_monotonic = time.monotonic()
        self.tokens_in = 0
        self.tokens_out = 0
        self.silence_prompts_sent = 0
        self._live: GeminiLiveSession | None = None
        self._stop_event = asyncio.Event()
        self._stream_ready = asyncio.Event()

    async def run(self) -> None:
        await self.ws.accept()
        self.call.status = "in_progress"
        self.call.answered_at = datetime.now(timezone.utc)
        if not self.call.started_at:
            self.call.started_at = self.call.answered_at
        self.db.commit()

        executor = DeterministicToolExecutor(
            db=self.db,
            business=self.business,
            ai_config=self.ai_config,
            call=self.call,
        )
        system_instruction = build_system_instruction(
            business=self.business,
            ai_config=self.ai_config,
            call=self.call,
            customer=self.customer,
        )

        async def _send_audio_to_carrier(pcm_24k: bytes) -> None:
            if not self.stream_sid:
                return
            carrier_bytes = convert_from_gemini_24k(
                pcm_24k,
                target_rate=self.carrier_sample_rate,
                target_encoding=self.carrier_encoding,
            )
            if carrier_bytes:
                b64 = base64.b64encode(carrier_bytes).decode("ascii")
                frame = self.adapter.format_ws_media(
                    b64, stream_sid=self.stream_sid, sample_rate=self.carrier_sample_rate
                )
                await self.ws.send_text(frame)

        async def _on_interrupted() -> None:
            if self.stream_sid:
                await self.ws.send_text(self.adapter.format_ws_clear(self.stream_sid))

        async def _on_transcript(speaker: str, text: str) -> None:
            clean = (text or "").strip()
            if not clean:
                return
            # Respect business recording/transcript privacy setting
            if not self.business.recording_enabled:
                return
            elapsed_ms = int((time.monotonic() - self.call_start_monotonic) * 1000)
            self.db.add(
                TranscriptTurn(
                    call_id=self.call.id,
                    business_id=self.business.id,
                    speaker=speaker,
                    text=clean,
                    timestamp_ms=elapsed_ms,
                )
            )
            self.db.commit()

        def _on_usage(t_in: int, t_out: int) -> None:
            self.tokens_in = max(self.tokens_in, t_in)
            self.tokens_out = max(self.tokens_out, t_out)

        self._live = GeminiLiveSession(
            system_instruction=system_instruction,
            voice_name=self.ai_config.voice_name,
            language_code=self.ai_config.primary_language,
            allowed_actions=self.ai_config.allowed_actions_json,
            tool_executor=executor,
            on_audio_24k=_send_audio_to_carrier,
            on_interrupted=_on_interrupted,
            on_transcript=_on_transcript,
            on_usage=_on_usage,
        )

        initial_prompt = (
            "The phone call just connected. Greet the caller warmly now."
            if self.call.direction == "inbound"
            else "The outbound call was just answered by the customer. Greet them warmly and state your purpose."
        )

        rx_task = asyncio.create_task(self._carrier_receive_loop(executor))
        # Wait for carrier 'start' frame so stream_sid and sample_rate are ready before AI speaks
        try:
            await asyncio.wait_for(self._stream_ready.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            pass

        live_task = asyncio.create_task(self._live.run(initial_prompt))
        silence_task = asyncio.create_task(self._silence_watchdog(executor))

        try:
            done, pending = await asyncio.wait(
                [live_task, rx_task, silence_task],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
            for t in done:
                exc = t.exception()
                if exc and not isinstance(exc, (WebSocketDisconnect, asyncio.CancelledError)):
                    logger.warning("Bridge task exited with error: %s", exc)
        finally:
            await self._live.close()
            self._finalize_call(executor)

    async def _carrier_receive_loop(self, executor: DeterministicToolExecutor) -> None:
        while not self._stop_event.is_set():
            raw = await self.ws.receive_text()
            ev = self.adapter.parse_ws_message(raw)
            if ev.stream_sid and not self.stream_sid:
                self.stream_sid = ev.stream_sid
            if ev.event_type == "start":
                self.carrier_sample_rate = ev.sample_rate or self.adapter.default_sample_rate
                self.carrier_encoding = ev.encoding or self.adapter.default_encoding
                self._stream_ready.set()
            elif ev.event_type == "media" and ev.audio_bytes:
                self.last_caller_audio_monotonic = time.monotonic()
                self.silence_prompts_sent = 0
                pcm_16k = normalize_to_gemini_16k(
                    ev.audio_bytes,
                    sample_rate=self.carrier_sample_rate,
                    encoding=self.carrier_encoding,
                )
                if self._live:
                    await self._live.send_audio_16k(pcm_16k)
            elif ev.event_type == "dtmf" and ev.dtmf_digit and self._live:
                await self._live.send_text(f"[Caller pressed phone keypad digit: {ev.dtmf_digit}]")
            elif ev.event_type == "stop":
                self._stop_event.set()
                break

            if executor.should_hangup:
                await asyncio.sleep(1.5)
                self._stop_event.set()
                break

    async def _silence_watchdog(self, executor: DeterministicToolExecutor) -> None:
        max_silence = max(6, self.ai_config.max_silence_seconds or 12)
        while not self._stop_event.is_set():
            await asyncio.sleep(2.0)
            silent_for = time.monotonic() - self.last_caller_audio_monotonic
            if silent_for >= max_silence and self._live:
                if self.silence_prompts_sent == 0:
                    self.silence_prompts_sent += 1
                    self.last_caller_audio_monotonic = time.monotonic()
                    await self._live.send_text(
                        "[System notice: Caller has been silent. Gently check if they can still hear you.]"
                    )
                else:
                    executor.should_hangup = True
                    self._stop_event.set()
                    break

    def _finalize_call(self, executor: DeterministicToolExecutor) -> None:
        ended = datetime.now(timezone.utc)
        duration = max(1, int(time.monotonic() - self.call_start_monotonic))
        self.call.ended_at = ended
        self.call.duration_seconds = duration
        if self.call.status not in {"escalated", "failed"}:
            self.call.status = "completed"

        minutes = duration / 60.0
        ai_cost = round(
            minutes * (self.settings.gemini_audio_in_inr_per_min + self.settings.gemini_audio_out_inr_per_min),
            2,
        )
        # Approximate blended India carrier rate (₹0.45/min)
        telecom_cost = round(minutes * 0.45, 2)
        self.call.gemini_tokens_in = self.tokens_in
        self.call.gemini_tokens_out = self.tokens_out
        self.call.estimated_ai_cost_inr = ai_cost
        self.call.estimated_telecom_cost_inr = telecom_cost
        self.call.total_cost_inr = round(ai_cost + telecom_cost, 2)

        if self.customer:
            self.customer.last_called_at = ended

        # Enqueue post-call feedback intelligence extraction
        self.db.add(
            BackgroundJob(
                business_id=self.business.id,
                job_type="analyze_call",
                payload_json={"call_id": self.call.id},
                status="pending",
            )
        )
        self.db.commit()
