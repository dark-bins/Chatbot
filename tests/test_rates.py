"""Tests for exchange rate service."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timezone, timedelta

from src.utils.rates import RatesService, RateSnapshot


class TestRateSnapshot:
    def test_is_stale_old(self):
        old = datetime.now(timezone.utc) - timedelta(hours=2)
        snap = RateSnapshot(bcv=40.0, usdt=41.0, eur=1.08, fetched_at=old)
        assert snap.is_stale() is True

    def test_is_stale_recent(self):
        recent = datetime.now(timezone.utc) - timedelta(minutes=30)
        snap = RateSnapshot(bcv=40.0, usdt=41.0, eur=1.08, fetched_at=recent)
        assert snap.is_stale() is False

    def test_is_stale_exactly_one_hour(self):
        exactly_one_hour = datetime.now(timezone.utc) - timedelta(hours=1, seconds=1)
        snap = RateSnapshot(bcv=40.0, usdt=41.0, eur=1.08, fetched_at=exactly_one_hour)
        assert snap.is_stale() is True


class TestRatesService:
    def _make_settings(self, tasa_bcv=40.0, tasa_usdt=41.0, tasa_eur=1.08):
        s = MagicMock()
        s.tasa_bcv = tasa_bcv
        s.tasa_usdt = tasa_usdt
        s.tasa_eur = tasa_eur
        return s

    def test_current_returns_settings_fallback_when_no_snapshot(self):
        settings = self._make_settings(tasa_bcv=39.5)
        service = RatesService(settings)
        snap = service.current
        assert snap.bcv == 39.5

    @pytest.mark.asyncio
    async def test_refresh_if_stale_calls_refresh_when_none(self):
        settings = self._make_settings()
        service = RatesService(settings)

        with patch.object(service, "refresh", new_callable=AsyncMock) as mock_refresh:
            mock_refresh.return_value = RateSnapshot(
                bcv=50.0, usdt=51.0, eur=1.1,
                fetched_at=datetime.now(timezone.utc)
            )
            await service.refresh_if_stale()
            mock_refresh.assert_called_once()

    @pytest.mark.asyncio
    async def test_refresh_if_stale_skips_when_fresh(self):
        settings = self._make_settings()
        service = RatesService(settings)
        service._snapshot = RateSnapshot(
            bcv=40.0, usdt=41.0, eur=1.08,
            fetched_at=datetime.now(timezone.utc)
        )
        with patch.object(service, "refresh", new_callable=AsyncMock) as mock_refresh:
            await service.refresh_if_stale()
            mock_refresh.assert_not_called()

    @pytest.mark.asyncio
    async def test_refresh_uses_fallback_on_all_failures(self):
        settings = self._make_settings(tasa_bcv=38.0, tasa_usdt=39.0, tasa_eur=1.07)
        service = RatesService(settings)

        with patch.object(service, "_fetch_bcv", new_callable=AsyncMock, return_value=None), \
             patch.object(service, "_fetch_usdt", new_callable=AsyncMock, return_value=None), \
             patch.object(service, "_fetch_eur", new_callable=AsyncMock, return_value=None):
            snap = await service.refresh()
            assert snap.bcv == 38.0
            assert snap.usdt == 39.0
            assert snap.eur == 1.07

    @pytest.mark.asyncio
    async def test_refresh_uses_live_data_when_available(self):
        settings = self._make_settings()
        service = RatesService(settings)

        with patch.object(service, "_fetch_bcv", new_callable=AsyncMock, return_value=42.5), \
             patch.object(service, "_fetch_usdt", new_callable=AsyncMock, return_value=43.0), \
             patch.object(service, "_fetch_eur", new_callable=AsyncMock, return_value=1.09):
            snap = await service.refresh()
            assert snap.bcv == 42.5
            assert snap.usdt == 43.0
            assert snap.eur == 1.09

    @pytest.mark.asyncio
    async def test_fetch_usdt_parses_paralelo(self):
        settings = self._make_settings()
        service = RatesService(settings)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {"nombre": "BCV", "promedio": 40.0},
            {"nombre": "Paralelo", "promedio": 41.5},
        ]

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)

        with patch("src.utils.rates.httpx.AsyncClient", return_value=mock_client):
            rate = await service._fetch_usdt()
            assert rate == 41.5

    @pytest.mark.asyncio
    async def test_fetch_bcv_parses_html(self):
        settings = self._make_settings()
        service = RatesService(settings)

        html = '''
        <div id="dolar">
            <strong class="strong-tb">42,15</strong>
        </div>
        '''
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = html

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)

        with patch("src.utils.rates.httpx.AsyncClient", return_value=mock_client):
            rate = await service._fetch_bcv()
            assert rate == 42.15


class TestGetRatesService:
    def test_returns_singleton(self):
        from src.utils.rates import get_rates_service, _service
        import src.utils.rates as rates_module
        rates_module._service = None  # reset
        s1 = get_rates_service()
        s2 = get_rates_service()
        assert s1 is s2
