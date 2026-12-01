import asyncio
import logging
from typing import Awaitable, Callable, Optional

from google import genai
from google.genai import types

from app.config import get_settings
from app.voice_engine.tools import DeterministicToolExecutor, get_gemini_tool_declarations

logger = logging.getLogger(__name__)


class GeminiLiveSession:
    """
    Manages a stateful bidirectional Gemini Live API WebSocket session with:
    - 16kHz PCM audio input -> 24kHz PCM audio output
    - ContextWindowCompression (SlidingWindow) for calls beyond 15 minutes
    - SessionResumption handling GoAway reconnects past 10 minutes
    - Live input/output audio transcriptions
    - Native barge-in interruption signaling
    - Deterministic tool calling
    """

    def __init__(
        self,
        system_instruction: str,
        voice_name: str,
        language_code: str,
        allowed_actions: list[str],
        tool_executor: DeterministicToolExecutor,
        on_audio_24k: Callable[[bytes], Awaitable[None]],
        on_interrupted: Callable[[], Awaitable[None]],
        on_transcript: Callable[[str, str], Awaitable[None]],
        on_usage: Optional[Callable[[int, int], None]] = None,
    ):
        self.settings = get_settings()
        self.system_instruction = system_instruction
        self.voice_name = voice_name or "Kore"
        self.language_code = language_code or "en-IN"
        self.allowed_actions = allowed_actions
        self.tool_executor = tool_executor
        self.on_audio_24k = on_audio_24k
        self.on_interrupted = on_interrupted
        self.on_transcript = on_transcript
        self.on_usage = on_usage

        self._session = None
        self._resumption_handle: Optional[str] = None
        self._closed = False
        self._client: Optional[genai.Client] = None
        self._send_lock = asyncio.Lock()

    def _build_config(self) -> types.LiveConnectConfig:
        resumption = (
            types.SessionResumptionConfig(handle=self._resumption_handle)
            if self._resumption_handle
            else types.SessionResumptionConfig()
        )
        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self.voice_name)
                ),
                language_code=self.language_code,
            ),
            system_instruction=types.Content(
                parts=[types.Part(text=self.system_instruction)]
            ),
            tools=get_gemini_tool_declarations(self.allowed_actions),
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow()
            ),
            session_resumption=resumption,
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
        )

    async def run(self, initial_prompt: str) -> None:
        if not self.settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")

        self._client = genai.Client(
            api_key=self.settings.gemini_api_key,
            http_options={"api_version": self.settings.gemini_live_api_version},
        )
        first_connect = True

        while not self._closed:
            config = self._build_config()
            reconnect_requested = False
            try:
                async with self._client.aio.live.connect(
                    model=self.settings.gemini_live_model,
                    config=config,
                ) as session:
                    self._session = session
                    if first_connect and initial_prompt:
                        first_connect = False
                        await self.send_text(initial_prompt)

                    async for response in session.receive():
                        if self._closed:
                            break

                        # Track session resumption handle updates
                        if getattr(response, "session_resumption_update", None):
                            upd = response.session_resumption_update
                            if getattr(upd, "resumable", False) and getattr(upd, "new_handle", None):
                                self._resumption_handle = upd.new_handle

                        if getattr(response, "go_away", None):
                            logger.info("Gemini Live GoAway received; reconnecting with session handle.")
                            reconnect_requested = True
                            break

                        # Track token usage
                        usage = getattr(response, "usage_metadata", None)
                        if usage and self.on_usage:
                            in_tok = getattr(usage, "prompt_token_count", 0) or 0
                            out_tok = getattr(usage, "response_token_count", 0) or 0
                            self.on_usage(in_tok, out_tok)

                        server_content = getattr(response, "server_content", None)
                        if server_content:
                            if getattr(server_content, "interrupted", False):
                                await self.on_interrupted()

                            in_tx = getattr(server_content, "input_transcription", None)
                            if in_tx and getattr(in_tx, "text", None):
                                await self.on_transcript("caller", in_tx.text)

                            out_tx = getattr(server_content, "output_transcription", None)
                            if out_tx and getattr(out_tx, "text", None):
                                await self.on_transcript("agent", out_tx.text)

                            model_turn = getattr(server_content, "model_turn", None)
                            if model_turn and getattr(model_turn, "parts", None):
                                for part in model_turn.parts:
                                    inline = getattr(part, "inline_data", None)
                                    if inline and getattr(inline, "data", None):
                                        await self.on_audio_24k(inline.data)

                        tool_call = getattr(response, "tool_call", None)
                        if tool_call and getattr(tool_call, "function_calls", None):
                            await self._handle_tool_calls(session, tool_call.function_calls)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("Gemini Live session error: %s", exc)
                if not reconnect_requested:
                    break
            finally:
                self._session = None

            if not reconnect_requested:
                break

    async def _handle_tool_calls(self, session, function_calls) -> None:
        responses: list[types.FunctionResponse] = []
        for fc in function_calls:
            result = self.tool_executor.execute(fc.name, dict(fc.args or {}))
            responses.append(
                types.FunctionResponse(
                    id=fc.id,
                    name=fc.name,
                    response=result,
                )
            )
        async with self._send_lock:
            await session.send_tool_response(function_responses=responses)

    async def send_audio_16k(self, pcm_16k_bytes: bytes) -> None:
        if self._closed or not self._session or not pcm_16k_bytes:
            return
        async with self._send_lock:
            await self._session.send_realtime_input(
                audio=types.Blob(data=pcm_16k_bytes, mime_type="audio/pcm;rate=16000")
            )

    async def send_text(self, text: str) -> None:
        if self._closed or not self._session or not text:
            return
        async with self._send_lock:
            await self._session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=text)]),
                turn_complete=True,
            )

    async def close(self) -> None:
        self._closed = True
        self._session = None
