"""
FastAPI webhook router for WaSenderAPI.

POST /webhook/whatsapp  → receives all WhatsApp events
Verifies X-Webhook-Signature against WASENDER_WEBHOOK_SECRET.
Enqueues ARQ job for async processing (<100ms response).
"""

import hashlib
import hmac
import json
from typing import Any, Dict

import structlog
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, status

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/webhook", tags=["webhook"])


def _verify_signature(body: bytes, secret: str, signature: str) -> bool:
    if not secret:
        return True  # dev mode: no secret configured
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.lstrip("sha256="))


@router.post("/whatsapp", status_code=status.HTTP_200_OK)
async def whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_webhook_signature: str = Header(default=""),
):
    from config import get_settings
    settings = get_settings()

    raw_body = await request.body()

    if settings.wasender_webhook_secret and not _verify_signature(
        raw_body, settings.wasender_webhook_secret, x_webhook_signature
    ):
        log.warning("webhook_signature_invalid")
        raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        payload: Dict[str, Any] = json.loads(raw_body)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    event_type = payload.get("type") or payload.get("event")

    # Only process incoming messages
    if event_type not in ("message", "messages", "incoming_message", None):
        return {"status": "ignored", "event": event_type}

    message_data = _extract_message(payload)
    if not message_data:
        return {"status": "no_message"}

    # Enqueue async processing
    background_tasks.add_task(_enqueue_message, message_data)
    return {"status": "queued"}


def _extract_message(payload: Dict[str, Any]) -> Dict[str, Any] | None:
    """Normalize WaSenderAPI payload to internal format."""
    # WaSenderAPI wraps messages in different shapes depending on version
    msg = payload.get("message") or payload.get("data") or payload
    if not msg:
        return None

    # Extract sender phone (strip @c.us / @s.whatsapp.net)
    raw_sender = msg.get("from") or msg.get("sender") or msg.get("chatId") or ""
    if "@g.us" in raw_sender:  # skip group messages
        return None
    sender = raw_sender.replace("@c.us", "").replace("@s.whatsapp.net", "")
    if not sender or "@" in sender:
        return None

    msg_id = msg.get("id") or msg.get("messageId") or ""
    msg_type = msg.get("type", "text").lower()
    body = msg.get("body") or msg.get("text") or msg.get("caption") or ""

    # Media fields
    media_url = msg.get("mediaUrl") or msg.get("url") or ""
    mime_type = msg.get("mimeType") or msg.get("mimetype") or ""

    return {
        "from": sender,
        "id": msg_id,
        "type": msg_type,
        "body": body,
        "media_url": media_url,
        "mime_type": mime_type,
        "raw": payload,
    }


async def _enqueue_message(message_data: Dict[str, Any]) -> None:
    """Enqueue message to ARQ worker if available, else process inline."""
    try:
        from arq import ArqRedis
        from config import get_settings
        settings = get_settings()

        pool = await ArqRedis.from_url(settings.redis_url)
        await pool.enqueue_job("process_whatsapp_message", message_data)
        await pool.aclose()
        log.info("message_enqueued", sender=message_data.get("from"), type=message_data.get("type"))
    except Exception as exc:
        log.warning("arq_enqueue_failed", error=str(exc))
        # Fallback: process inline (dev mode)
        try:
            from src.workers.message_worker import process_whatsapp_message
            await process_whatsapp_message(None, message_data)
        except Exception as inner:
            log.error("inline_processing_failed", error=str(inner))
