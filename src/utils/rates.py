"""
Servicio de tasas de cambio.

Fuentes:
  BCV   → bcv.org.ve  (scraping HTML)
  USDT  → ve.dolarapi.com/v1/dolares  (JSON, objeto "Paralelo")
  EUR   → calculado desde la tasa EUR del BCV

Fallback: DB → settings.tasa_bcv / settings.tasa_usdt / settings.tasa_eur
"""

import re
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx
import structlog

log = structlog.get_logger(__name__)

STALE_AFTER = timedelta(hours=1)


@dataclass
class RateSnapshot:
    bcv: float
    usdt: float
    eur: float
    fetched_at: datetime

    def is_stale(self) -> bool:
        return datetime.now(timezone.utc) - self.fetched_at > STALE_AFTER


class RatesService:
    """Singleton-friendly service; call refresh_if_stale() before using rates."""

    _snapshot: Optional[RateSnapshot] = None

    def __init__(self, settings=None):
        if settings is None:
            from config import get_settings
            settings = get_settings()
        self._settings = settings

    @property
    def current(self) -> RateSnapshot:
        if self._snapshot is None:
            return RateSnapshot(
                bcv=self._settings.tasa_bcv,
                usdt=self._settings.tasa_usdt,
                eur=self._settings.tasa_eur,
                fetched_at=datetime.now(timezone.utc),
            )
        return self._snapshot

    async def refresh_if_stale(self) -> RateSnapshot:
        if self._snapshot is None or self._snapshot.is_stale():
            await self.refresh()
        return self._snapshot or self.current

    async def refresh(self) -> RateSnapshot:
        bcv = await self._fetch_bcv()
        usdt = await self._fetch_usdt()
        eur = await self._fetch_eur()
        self._snapshot = RateSnapshot(
            bcv=bcv or self._settings.tasa_bcv,
            usdt=usdt or self._settings.tasa_usdt,
            eur=eur or self._settings.tasa_eur,
            fetched_at=datetime.now(timezone.utc),
        )
        log.info("rates_refreshed", bcv=self._snapshot.bcv, usdt=self._snapshot.usdt, eur=self._snapshot.eur)
        return self._snapshot

    async def _fetch_bcv(self) -> Optional[float]:
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                resp = await client.get("https://www.bcv.org.ve/")
                resp.raise_for_status()
                html = resp.text

            # BCV HTML: <div id="dolar">...<strong class="strong-tb">60,12</strong>
            match = re.search(
                r'id=["\']dolar["\'].*?<strong[^>]*class=["\'][^"\']*strong-tb[^"\']*["\'][^>]*>\s*([\d,\.]+)\s*</strong>',
                html, re.DOTALL | re.IGNORECASE
            )
            if not match:
                # Try alternate pattern
                match = re.search(r'id="dolar"[^>]*>.*?<strong>([\d,\.]+)</strong>', html, re.DOTALL)
            if match:
                raw = match.group(1).replace(".", "").replace(",", ".")
                rate = float(raw)
                if rate > 1:
                    log.info("bcv_rate_fetched", rate=rate)
                    return rate
        except Exception as exc:
            log.warning("bcv_fetch_failed", error=str(exc))
        return None

    async def _fetch_usdt(self) -> Optional[float]:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get("https://ve.dolarapi.com/v1/dolares")
                resp.raise_for_status()
                data = resp.json()

            for item in data:
                if isinstance(item, dict) and item.get("nombre", "").lower() == "paralelo":
                    rate = float(item.get("promedio") or item.get("venta") or 0)
                    if rate > 1:
                        log.info("usdt_rate_fetched", rate=rate)
                        return rate
        except Exception as exc:
            log.warning("usdt_fetch_failed", error=str(exc))
        return None

    async def _fetch_eur(self) -> Optional[float]:
        """Returns EUR/USD rate (how many USD per 1 EUR)."""
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                resp = await client.get("https://www.bcv.org.ve/")
                resp.raise_for_status()
                html = resp.text

            match = re.search(
                r'id=["\']euro["\'].*?<strong[^>]*class=["\'][^"\']*strong-tb[^"\']*["\'][^>]*>\s*([\d,\.]+)\s*</strong>',
                html, re.DOTALL | re.IGNORECASE
            )
            if not match:
                match = re.search(r'id="euro"[^>]*>.*?<strong>([\d,\.]+)</strong>', html, re.DOTALL)
            if match:
                raw = match.group(1).replace(".", "").replace(",", ".")
                bcv_eur_bs = float(raw)
                bcv_usd_bs = self._snapshot.bcv if self._snapshot else self._settings.tasa_bcv
                if bcv_usd_bs > 0 and bcv_eur_bs > 0:
                    eur_usd = bcv_eur_bs / bcv_usd_bs
                    log.info("eur_rate_calculated", eur_usd=eur_usd)
                    return round(eur_usd, 4)
        except Exception as exc:
            log.warning("eur_fetch_failed", error=str(exc))
        return None


# Module-level singleton
_service: Optional[RatesService] = None


def get_rates_service() -> RatesService:
    global _service
    if _service is None:
        _service = RatesService()
    return _service
