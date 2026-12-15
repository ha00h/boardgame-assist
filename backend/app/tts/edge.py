"""edge-tts 기반 한국어 어둠의 군주 내레이션 음성 합성."""
from __future__ import annotations

from collections import OrderedDict
import os

import edge_tts

DEFAULT_VOICE = os.getenv("EDGE_TTS_VOICE", "ko-KR-InJoonNeural")
OVERLORD_PITCH = os.getenv("EDGE_TTS_PITCH", "-18Hz")
OVERLORD_RATE = os.getenv("EDGE_TTS_RATE", "-6%")
_CACHE_MAX = 64

_audio_cache: OrderedDict[tuple[str, str, str, str], bytes] = OrderedDict()


async def synthesize_korean_mp3(
    text: str,
    *,
    voice: str = DEFAULT_VOICE,
    pitch: str = OVERLORD_PITCH,
    rate: str = OVERLORD_RATE,
) -> bytes:
    """텍스트를 MP3 바이트로 합성한다 (동일 문장은 메모리 LRU 캐시 재사용)."""
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("합성할 텍스트가 비어 있습니다.")

    cache_key = (cleaned, voice, pitch, rate)
    cached = _audio_cache.get(cache_key)
    if cached is not None:
        _audio_cache.move_to_end(cache_key)
        return cached

    communicate = edge_tts.Communicate(
        cleaned,
        voice=voice,
        pitch=pitch,
        rate=rate,
    )
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])

    audio = b"".join(chunks)
    if not audio:
        raise RuntimeError("edge-tts가 오디오 데이터를 반환하지 않았습니다.")

    _audio_cache[cache_key] = audio
    if len(_audio_cache) > _CACHE_MAX:
        _audio_cache.popitem(last=False)
    return audio
