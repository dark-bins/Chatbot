"""
ARQ async worker.

Jobs:
  process_whatsapp_message  → main message handler
  refresh_exchange_rates    → cron: every hour
  cleanup_old_uploads       → cron: 3am daily
"""

import asyncio
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict

import structlog
from arq import cron
from arq.connections import RedisSettings

log = structlog.get_logger(__name__)

UPLOADS_DIR = Path("data/uploads")


async def process_whatsapp_message(ctx: Any, message_data: Dict[str, Any]) -> None:
    sender = message_data.get("from", "")
    msg_type = message_data.get("type", "text").lower()
    body = message_data.get("body", "")
    media_url = message_data.get("media_url", "")
    mime_type = message_data.get("mime_type", "")
    msg_id = message_data.get("id", "")

    log.info("worker_processing", sender=sender, type=msg_type)

    # Import here to avoid circular imports at module load
    from config import get_settings
    from src.models.database import AsyncSessionLocal
    from src.webhooks.whatsapp_client import WhatsAppClient
    from src.ai.deepseek_provider import DeepSeekProvider
    from src.bot.admin_handler import AdminHandler
    from src.bot.orchestrator import BotOrchestrator

    settings = get_settings()
    wa_client = WhatsAppClient(settings)
    ai_provider = DeepSeekProvider(settings)

    async with AsyncSessionLocal() as db:
        # Check if admin command first
        admin_handler = AdminHandler(db, settings)
        if admin_handler.is_admin(sender) and msg_type == "text" and body.startswith("/"):
            response = await admin_handler.handle(sender, body)
            if response:
                await wa_client.send_message(sender, response)
                await db.commit()
                return

        orchestrator = BotOrchestrator(db, wa_client, ai_provider, settings)

        if msg_type == "text":
            await orchestrator.handle_text(sender, body, msg_id)
        elif msg_type in ("audio", "voice", "ptt"):
            await orchestrator.handle_audio(sender, media_url, msg_id)
        elif msg_type == "image":
            await orchestrator.handle_image(sender, media_url, body or "", msg_id)
        else:
            log.info("unsupported_message_type", type=msg_type, sender=sender)

        await db.commit()


async def refresh_exchange_rates(ctx: Any) -> None:
    from src.utils.rates import get_rates_service
    service = get_rates_service()
    snap = await service.refresh()
    log.info("cron_rates_refreshed", bcv=snap.bcv, usdt=snap.usdt)

    # Persist to DB
    try:
        from config import get_settings
        from src.models.database import AsyncSessionLocal
        from src.models.entities import ExchangeRate
        from sqlalchemy import select, delete

        async with AsyncSessionLocal() as db:
            await db.execute(delete(ExchangeRate))
            for currency, rate in [("BCV", snap.bcv), ("USDT", snap.usdt), ("EUR", snap.eur)]:
                db.add(ExchangeRate(currency=currency, rate=rate, source="cron"))
            await db.commit()
    except Exception as exc:
        log.warning("rates_db_save_failed", error=str(exc))


async def cleanup_old_uploads(ctx: Any) -> None:
    if not UPLOADS_DIR.exists():
        return
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    deleted = 0
    for filepath in UPLOADS_DIR.iterdir():
        if filepath.is_file():
            mtime = datetime.fromtimestamp(filepath.stat().st_mtime, tz=timezone.utc)
            if mtime < cutoff:
                filepath.unlink(missing_ok=True)
                deleted += 1
    log.info("uploads_cleaned", deleted=deleted)


async def startup(ctx: Any) -> None:
    from config import get_settings
    from src.models.database import init_db
    settings = get_settings()
    await init_db()
    log.info("worker_started", env=settings.app_env)


async def shutdown(ctx: Any) -> None:
    log.info("worker_stopped")


class WorkerSettings:
    from config import get_settings as _get_settings
    _s = _get_settings()

    redis_settings = RedisSettings.from_dsn(
        os.environ.get("REDIS_URL", "redis://localhost:6379")
    )
    functions = [process_whatsapp_message]
    on_startup = startup
    on_shutdown = shutdown
    cron_jobs = [
        cron(refresh_exchange_rates, hour={*range(0, 24)}, minute=0),  # every hour
        cron(cleanup_old_uploads, hour=3, minute=0),                   # 3am daily
    ]
    max_jobs = 10
    job_timeout = 60
