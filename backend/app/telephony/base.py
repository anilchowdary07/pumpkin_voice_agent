from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class InboundWebhookInfo:
    provider_call_sid: str
    from_number: str
    to_number: str
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StatusWebhookInfo:
    provider_call_sid: str
    normalized_status: str  # initiated, ringing, in_progress, completed, busy, no_answer, failed
    duration_seconds: int = 0
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MediaEvent:
    event_type: str  # connected, start, media, dtmf, mark, stop, unknown
    stream_sid: str = ""
    call_sid: str = ""
    audio_bytes: bytes = b""
    sample_rate: int = 16000
    encoding: str = "l16"
    dtmf_digit: str = ""


class TelephonyAdapter(ABC):
    provider_name: str
    default_sample_rate: int = 16000
    default_encoding: str = "l16"

    @abstractmethod
    def parse_inbound_webhook(self, data: Dict[str, Any]) -> InboundWebhookInfo:
        ...

    @abstractmethod
    def parse_status_webhook(self, data: Dict[str, Any]) -> StatusWebhookInfo:
        ...

    @abstractmethod
    def build_stream_response(self, ws_url: str, call_id: str, sample_rate: int = 16000) -> Dict[str, Any]:
        """Return {'content_type': ..., 'body': ...} for the carrier's HTTP answer webhook."""
        ...

    @abstractmethod
    def parse_ws_message(self, raw_text: str) -> MediaEvent:
        ...

    @abstractmethod
    def format_ws_media(self, audio_b64: str, stream_sid: str, sample_rate: int = 16000) -> str:
        ...

    @abstractmethod
    def format_ws_clear(self, stream_sid: str) -> str:
        ...

    @abstractmethod
    async def initiate_outbound_call(
        self,
        from_number: str,
        to_number: str,
        answer_url: str,
        status_callback_url: str,
        call_id: str,
    ) -> str:
        """Initiate an outbound call via carrier REST API and return provider_call_sid."""
        ...

    async def hangup_call(self, provider_call_sid: str) -> bool:
        return False

    async def transfer_call(self, provider_call_sid: str, target_number: str) -> bool:
        return False
