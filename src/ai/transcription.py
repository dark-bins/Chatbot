"""Groq Whisper voice transcription service."""

import structlog
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

log = structlog.get_logger(__name__)


class TranscriptionService:
    def __init__(self, settings=None):
        if settings is None:
            from config import get_settings
            settings = get_settings()
        self._settings = settings
        self._client = AsyncOpenAI(
            api_key=settings.groq_api_key,
            base_url=settings.groq_base_url,
        )

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=5))
    async def transcribe(self, audio_bytes: bytes, mime_type: str = "audio/ogg") -> str:
        ext_map = {
            "audio/ogg": "ogg",
            "audio/mpeg": "mp3",
            "audio/mp4": "mp4",
            "audio/wav": "wav",
            "audio/webm": "webm",
        }
        ext = ext_map.get(mime_type, "ogg")
        filename = f"audio.{ext}"

        import io
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename

        result = await self._client.audio.transcriptions.create(
            model=self._settings.groq_model,
            file=audio_file,
            language="es",
        )
        text = result.text.strip()
        log.info("transcription_done", chars=len(text))
        return text
