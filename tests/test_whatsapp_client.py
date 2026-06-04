"""Tests for WaSenderAPI WhatsApp client."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def _make_settings():
    s = MagicMock()
    s.wasender_api_key = "test_api_key"
    s.wasender_session_id = "valentina"
    s.wasender_api_base = "https://wasenderapi.com/api"
    s.public_base_url = "https://example.com"
    return s


class TestWhatsAppClient:
    @pytest.mark.asyncio
    async def test_send_message_success(self):
        from src.webhooks.whatsapp_client import WhatsAppClient
        client = WhatsAppClient(_make_settings())

        mock_resp = MagicMock()
        mock_resp.status_code = 200

        mock_http = AsyncMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=False)
        mock_http.post = AsyncMock(return_value=mock_resp)

        with patch("src.webhooks.whatsapp_client.httpx.AsyncClient", return_value=mock_http):
            result = await client.send_message("584128503091", "Hola!")
            assert result is True

    @pytest.mark.asyncio
    async def test_send_message_failure(self):
        from src.webhooks.whatsapp_client import WhatsAppClient
        client = WhatsAppClient(_make_settings())

        mock_resp = MagicMock()
        mock_resp.status_code = 401
        mock_resp.text = "Unauthorized"

        mock_http = AsyncMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=False)
        mock_http.post = AsyncMock(return_value=mock_resp)

        with patch("src.webhooks.whatsapp_client.httpx.AsyncClient", return_value=mock_http):
            result = await client.send_message("584128503091", "Hola!")
            assert result is False

    @pytest.mark.asyncio
    async def test_send_message_network_error(self):
        from src.webhooks.whatsapp_client import WhatsAppClient
        client = WhatsAppClient(_make_settings())

        mock_http = AsyncMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=False)
        mock_http.post = AsyncMock(side_effect=Exception("Connection refused"))

        with patch("src.webhooks.whatsapp_client.httpx.AsyncClient", return_value=mock_http):
            result = await client.send_message("584128503091", "Hola!")
            assert result is False

    @pytest.mark.asyncio
    async def test_send_image_success(self):
        from src.webhooks.whatsapp_client import WhatsAppClient
        client = WhatsAppClient(_make_settings())

        mock_resp = MagicMock()
        mock_resp.status_code = 200

        mock_http = AsyncMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=False)
        mock_http.post = AsyncMock(return_value=mock_resp)

        with patch("src.webhooks.whatsapp_client.httpx.AsyncClient", return_value=mock_http):
            result = await client.send_image("584128503091", "https://example.com/img.jpg", "Caption")
            assert result is True

    @pytest.mark.asyncio
    async def test_download_media_success(self):
        from src.webhooks.whatsapp_client import WhatsAppClient
        client = WhatsAppClient(_make_settings())

        mock_resp = MagicMock()
        mock_resp.content = b"fake_image_bytes"
        mock_resp.raise_for_status = MagicMock()

        mock_http = AsyncMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=False)
        mock_http.get = AsyncMock(return_value=mock_resp)

        with patch("src.webhooks.whatsapp_client.httpx.AsyncClient", return_value=mock_http):
            result = await client.download_media("https://example.com/img.jpg")
            assert result == b"fake_image_bytes"

    @pytest.mark.asyncio
    async def test_download_media_failure(self):
        from src.webhooks.whatsapp_client import WhatsAppClient
        client = WhatsAppClient(_make_settings())

        mock_http = AsyncMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=False)
        mock_http.get = AsyncMock(side_effect=Exception("Network error"))

        with patch("src.webhooks.whatsapp_client.httpx.AsyncClient", return_value=mock_http):
            result = await client.download_media("https://example.com/img.jpg")
            assert result is None

    @pytest.mark.asyncio
    async def test_save_image_locally(self, tmp_path):
        from src.webhooks.whatsapp_client import WhatsAppClient, UPLOADS_DIR
        client = WhatsAppClient(_make_settings())

        with patch("src.webhooks.whatsapp_client.UPLOADS_DIR", tmp_path):
            with patch("src.webhooks.whatsapp_client.aiofiles.open") as mock_open:
                mock_file = AsyncMock()
                mock_file.__aenter__ = AsyncMock(return_value=mock_file)
                mock_file.__aexit__ = AsyncMock(return_value=False)
                mock_open.return_value = mock_file

                url = await client.save_image_locally(b"test_bytes", "image/jpeg")
                assert url is not None
                assert url.startswith("https://example.com/uploads/")
                assert url.endswith(".jpg")
