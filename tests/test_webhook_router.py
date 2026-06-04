"""Tests for webhook router."""

import json
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient


def _make_payload(msg_type="text", body="Hola", sender="584128001111"):
    return {
        "type": "message",
        "message": {
            "from": f"{sender}@c.us",
            "id": "msg_001",
            "type": msg_type,
            "body": body,
        }
    }


class TestWebhookRouter:
    def _get_client(self):
        from src.webhooks.router import router
        from fastapi import FastAPI
        app = FastAPI()
        app.include_router(router)
        return TestClient(app)

    def test_webhook_returns_200(self):
        client = self._get_client()
        payload = _make_payload()
        with patch("src.webhooks.router._enqueue_message", new_callable=AsyncMock):
            resp = client.post("/webhook/whatsapp", json=payload)
        assert resp.status_code == 200

    def test_webhook_invalid_json(self):
        client = self._get_client()
        resp = client.post(
            "/webhook/whatsapp",
            content=b"not json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 400

    def test_webhook_queued_response(self):
        client = self._get_client()
        payload = _make_payload()
        with patch("src.webhooks.router._enqueue_message", new_callable=AsyncMock):
            resp = client.post("/webhook/whatsapp", json=payload)
        data = resp.json()
        assert data.get("status") == "queued"

    def test_webhook_ignores_non_message_event(self):
        client = self._get_client()
        payload = {"type": "status_update", "data": {}}
        resp = client.post("/webhook/whatsapp", json=payload)
        assert resp.status_code == 200
        assert resp.json().get("status") == "ignored"


class TestExtractMessage:
    def test_extracts_text_message(self):
        from src.webhooks.router import _extract_message
        payload = _make_payload(msg_type="text", body="Hola")
        result = _extract_message(payload)
        assert result is not None
        assert result["from"] == "584128001111"
        assert result["type"] == "text"
        assert result["body"] == "Hola"

    def test_strips_c_us_suffix(self):
        from src.webhooks.router import _extract_message
        payload = {"message": {"from": "584128001111@c.us", "type": "text", "body": "test"}}
        result = _extract_message(payload)
        assert result["from"] == "584128001111"

    def test_strips_s_whatsapp_suffix(self):
        from src.webhooks.router import _extract_message
        payload = {"message": {"from": "584128001111@s.whatsapp.net", "type": "text", "body": "test"}}
        result = _extract_message(payload)
        assert result["from"] == "584128001111"

    def test_skips_group_messages(self):
        from src.webhooks.router import _extract_message
        payload = {"message": {"from": "120363001234567@g.us", "type": "text", "body": "test"}}
        result = _extract_message(payload)
        assert result is None

    def test_extracts_image_message(self):
        from src.webhooks.router import _extract_message
        payload = {
            "message": {
                "from": "584128001111@c.us",
                "type": "image",
                "mediaUrl": "https://example.com/img.jpg",
                "caption": "comprobante",
            }
        }
        result = _extract_message(payload)
        assert result["type"] == "image"
        assert result["media_url"] == "https://example.com/img.jpg"

    def test_extracts_audio_message(self):
        from src.webhooks.router import _extract_message
        payload = {
            "message": {
                "from": "584128001111@c.us",
                "type": "audio",
                "mediaUrl": "https://example.com/audio.ogg",
            }
        }
        result = _extract_message(payload)
        assert result["type"] == "audio"

    def test_returns_none_for_empty_payload(self):
        from src.webhooks.router import _extract_message
        result = _extract_message({})
        assert result is None
