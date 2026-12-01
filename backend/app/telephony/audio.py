import numpy as np

# G.711 mu-law bias and clip constants
_MULAW_BIAS = 0x84
_MULAW_CLIP = 32635


def pcm16_resample(audio_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Resample mono 16-bit little-endian PCM using numpy linear interpolation."""
    if not audio_bytes or src_rate == dst_rate:
        return audio_bytes

    samples = np.frombuffer(audio_bytes, dtype="<i2").astype(np.float32)
    if samples.size == 0:
        return b""

    dst_len = max(1, int(round(samples.size * dst_rate / src_rate)))
    x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
    resampled = np.interp(x_new, x_old, samples)
    return np.clip(np.round(resampled), -32768, 32767).astype("<i2").tobytes()


def ulaw_to_pcm16(ulaw_bytes: bytes) -> bytes:
    """Decode 8-bit G.711 mu-law bytes into 16-bit little-endian linear PCM."""
    if not ulaw_bytes:
        return b""
    u = np.frombuffer(ulaw_bytes, dtype=np.uint8) ^ 0xFF
    sign = u & 0x80
    exponent = (u >> 4) & 0x07
    mantissa = u & 0x0F
    magnitude = ((mantissa << 3) + _MULAW_BIAS) << exponent
    magnitude = magnitude - _MULAW_BIAS
    pcm = np.where(sign != 0, -magnitude, magnitude).astype("<i2")
    return pcm.tobytes()


def pcm16_to_ulaw(pcm_bytes: bytes) -> bytes:
    """Encode 16-bit little-endian linear PCM bytes into 8-bit G.711 mu-law."""
    if not pcm_bytes:
        return b""
    samples = np.frombuffer(pcm_bytes, dtype="<i2").astype(np.int32)
    sign = np.where(samples < 0, 0x80, 0x00)
    magnitude = np.minimum(np.abs(samples), _MULAW_CLIP) + _MULAW_BIAS

    exponent = np.zeros_like(magnitude)
    for exp in range(7, 0, -1):
        mask = (magnitude >= (1 << (exp + 7))) & (exponent == 0)
        exponent = np.where(mask, exp, exponent)

    mantissa = (magnitude >> (exponent + 3)) & 0x0F
    ulaw = (~(sign | (exponent << 4) | mantissa)) & 0xFF
    return ulaw.astype(np.uint8).tobytes()


def normalize_to_gemini_16k(raw_bytes: bytes, sample_rate: int, encoding: str = "l16") -> bytes:
    """Convert incoming carrier audio (l16 or mulaw at 8k/16k/24k) to 16kHz 16-bit PCM for Gemini Live."""
    if not raw_bytes:
        return b""
    pcm = ulaw_to_pcm16(raw_bytes) if encoding.lower() in {"mulaw", "ulaw", "pcmu"} else raw_bytes
    return pcm16_resample(pcm, sample_rate, 16000)


def convert_from_gemini_24k(pcm_24k_bytes: bytes, target_rate: int, target_encoding: str = "l16") -> bytes:
    """Convert Gemini Live 24kHz 16-bit PCM output into the carrier's expected format."""
    if not pcm_24k_bytes:
        return b""
    pcm = pcm16_resample(pcm_24k_bytes, 24000, target_rate)
    if target_encoding.lower() in {"mulaw", "ulaw", "pcmu"}:
        return pcm16_to_ulaw(pcm)
    return pcm
