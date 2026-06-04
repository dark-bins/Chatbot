"""
WaSenderAPI client.

Docs: https://wasenderapi.com/api-docs
Session-based WhatsApp API (QR scan, not Meta Cloud).
"""

import os
import uuid
from pathlib import Path
from typing import Optional

import aiofiles
import httpx
import structlog

log = structlog.get_logger(__name__)

UPLOADS_DIR = Path("data/uploads")
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


class WhatsAppClient:
    def __init__(self, settings=None):
        if settings is None:
            from config import get_settings
            settings = get_settings()
        self._settings = settings
        self._base = settings.wasender_api_base
        self._headers = {
            "Authorization": f"Bearer {settings.wasender_api_key}",
            "Content-Type": "application/json",
        }

    async def send_message(self, to: str, text: str) -> bool:
        payload = {
            "session": self._settings.wasender_session_id,
            "to": f"{to}@c.us",
            "type": "text",
            "text": text,
        }
        return await self._post("/send-message", payload)

    async def send_image(self, to: str, image_url: str, caption: str = "") -> bool:
        payload = {
            "session": self._settings.wasender_session_id,
            "to": f"{to}@c.us",
            "type": "image",
            "url": image_url,
            "caption": caption,
        }
        return await self._post("/send-message", payload)

    async def send_audio(self, to: str, audio_url: str) -> bool:
        payload = {
            "session": self._settings.wasender_session_id,
            "to": f"{to}@c.us",
            "type": "audio",
            "url": audio_url,
        }
        return await self._post("/send-message", payload)

    async def download_media(self, media_url: str, auth_token: Optional[str] = None) -> Optional[bytes]:
        headers = {}
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        try:
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                resp = await client.get(media_url, headers=headers)
                resp.raise_for_status()
                return resp.content
        except Exception as exc:
            log.warning("media_download_failed", url=media_url, error=str(exc))
            return None

    async def save_image_locally(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> Optional[str]:
        ext_map = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
        ext = ext_map.get(mime_type, "jpg")
        filename = f"{uuid.uuid4().hex}.{ext}"
        filepath = UPLOADS_DIR / filename
        try:
            async with aiofiles.open(filepath, "wb") as f:
                await f.write(image_bytes)
            public_url = f"{self._settings.public_base_url}/uploads/{filename}"
            log.info("image_saved_locally", filename=filename, url=public_url)
            return public_url
        except Exception as exc:
            log.error("image_save_failed", error=str(exc))
            return None

    async def _post(self, path: str, payload: dict) -> bool:
        url = f"{self._base}{path}"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(url, json=payload, headers=self._headers)
                if resp.status_code in (200, 201):
                    log.info("wasender_ok", path=path, to=payload.get("to", ""))
                    return True
                log.warning("wasender_error", path=path, status=resp.status_code, body=resp.text[:200])
                return False
        except Exception as exc:
            log.error("wasender_request_failed", path=path, error=str(exc))
            return False
