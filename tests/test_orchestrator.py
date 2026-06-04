"""Tests for BotOrchestrator."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from src.models.entities import (
    Customer, Conversation, ConversationState, Message, Product,
    ProductCategory, AccountType,
)
from src.bot.orchestrator import BotOrchestrator


def _make_settings():
    s = MagicMock()
    s.admin_phone_list = ["584128503091"]
    s.wasender_api_key = "key"
    s.pago_movil_phone = "04245471390"
    s.pago_movil_bank = "Banco Provincial (BBVA)"
    s.pago_movil_cedula = "27563345"
    s.zelle_email = "darkbins88@gmail.com"
    s.binance_email = "darkbins88@gmail.com"
    s.zinli_email = "darkbins88@gmail.com"
    return s


def _make_wa():
    wa = MagicMock()
    wa.send_message = AsyncMock(return_value=True)
    wa.send_image = AsyncMock(return_value=True)
    wa.download_media = AsyncMock(return_value=b"fake_bytes")
    wa.save_image_locally = AsyncMock(return_value="https://example.com/uploads/test.jpg")
    return wa


def _make_ai(reply="Épale! Acá Valentina, dime 👋"):
    ai = MagicMock()
    ai.chat = AsyncMock(return_value=reply)
    return ai


class TestBotOrchestratorHandleText:
    @pytest.mark.asyncio
    async def test_creates_customer_on_first_message(self, db):
        wa = _make_wa()
        ai = _make_ai()
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        with pytest.MonkeyPatch().context() as mp:
            mp.setattr(
                "src.bot.orchestrator.BotOrchestrator._build_system_prompt",
                AsyncMock(return_value="system_prompt")
            )
            await orchestrator.handle_text("584129000001", "Hola")

        from sqlalchemy import select
        result = await db.execute(select(Customer).where(Customer.phone_number == "584129000001"))
        customer = result.scalar_one_or_none()
        assert customer is not None

    @pytest.mark.asyncio
    async def test_sends_ai_reply(self, db):
        wa = _make_wa()
        ai = _make_ai("Buenas! Valentina aquí 🙌")
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        with pytest.MonkeyPatch().context() as mp:
            mp.setattr(
                "src.bot.orchestrator.BotOrchestrator._build_system_prompt",
                AsyncMock(return_value="system_prompt")
            )
            await orchestrator.handle_text("584129000002", "Hola")

        wa.send_message.assert_called_once()
        call_args = wa.send_message.call_args
        assert "Valentina" in call_args[0][1]

    @pytest.mark.asyncio
    async def test_blocked_customer_ignored(self, db):
        wa = _make_wa()
        ai = _make_ai()

        from sqlalchemy import select
        c = Customer(phone_number="584129000003", is_blocked=True)
        db.add(c)
        await db.flush()

        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())
        await orchestrator.handle_text("584129000003", "Hola")
        wa.send_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_captures_email_from_message(self, db):
        wa = _make_wa()
        ai = _make_ai()
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        with pytest.MonkeyPatch().context() as mp:
            mp.setattr(
                "src.bot.orchestrator.BotOrchestrator._build_system_prompt",
                AsyncMock(return_value="system_prompt")
            )
            await orchestrator.handle_text("584129000004", "mi correo es test@example.com")

        from sqlalchemy import select
        result = await db.execute(select(Customer).where(Customer.phone_number == "584129000004"))
        customer = result.scalar_one()
        assert customer.email == "test@example.com"

    @pytest.mark.asyncio
    async def test_payment_intent_notifies_admin(self, db):
        wa = _make_wa()
        ai = _make_ai()
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        with pytest.MonkeyPatch().context() as mp:
            mp.setattr(
                "src.bot.orchestrator.BotOrchestrator._build_system_prompt",
                AsyncMock(return_value="system_prompt")
            )
            await orchestrator.handle_text("584129000005", "ya hice el pago por zelle")

        # Admin should have been notified
        calls = wa.send_message.call_args_list
        admin_calls = [c for c in calls if c[0][0] == "584128503091"]
        assert len(admin_calls) >= 1

    @pytest.mark.asyncio
    async def test_support_request_escalates(self, db):
        wa = _make_wa()
        ai = _make_ai()
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        await orchestrator.handle_text("584129000006", "necesito hablar con soporte")

        # Should send to admin
        calls = wa.send_message.call_args_list
        admin_calls = [c for c in calls if c[0][0] == "584128503091"]
        assert len(admin_calls) >= 1

        # Should send to client too
        client_calls = [c for c in calls if c[0][0] == "584129000006"]
        assert len(client_calls) >= 1


class TestBotOrchestratorHandleImage:
    @pytest.mark.asyncio
    async def test_image_forwarded_to_admin(self, db):
        wa = _make_wa()
        ai = _make_ai()
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        await orchestrator.handle_image(
            "584129000010",
            "https://example.com/comprobante.jpg",
            "comprobante pago movil",
        )

        # Admin should receive the image
        wa.send_image.assert_called_once()
        call = wa.send_image.call_args
        assert call[0][0] == "584128503091"

    @pytest.mark.asyncio
    async def test_client_gets_acknowledgment(self, db):
        wa = _make_wa()
        ai = _make_ai()
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        await orchestrator.handle_image(
            "584129000011",
            "https://example.com/img.jpg",
            "",
        )

        # Client should receive acknowledgment
        calls = wa.send_message.call_args_list
        client_calls = [c for c in calls if c[0][0] == "584129000011"]
        assert len(client_calls) >= 1

    @pytest.mark.asyncio
    async def test_image_download_failure_sends_text_to_admin(self, db):
        wa = _make_wa()
        wa.download_media = AsyncMock(return_value=None)
        ai = _make_ai()
        orchestrator = BotOrchestrator(db, wa, ai, _make_settings())

        await orchestrator.handle_image("584129000012", "https://example.com/img.jpg", "")

        # Admin should still get text notification
        calls = wa.send_message.call_args_list
        admin_calls = [c for c in calls if c[0][0] == "584128503091"]
        assert len(admin_calls) >= 1


class TestBuildCatalogText:
    @pytest.mark.asyncio
    async def test_empty_catalog_message(self, db):
        orchestrator = BotOrchestrator(db, _make_wa(), _make_ai(), _make_settings())
        text = await orchestrator._build_catalog_text()
        assert "Sin productos" in text

    @pytest.mark.asyncio
    async def test_catalog_shows_active_products(self, db, sample_product):
        orchestrator = BotOrchestrator(db, _make_wa(), _make_ai(), _make_settings())
        text = await orchestrator._build_catalog_text()
        assert sample_product.name in text
        assert "$10" in text

    @pytest.mark.asyncio
    async def test_catalog_hides_inactive_products(self, db):
        p = Product(
            category=ProductCategory.AI_TOOL,
            account_type=AccountType.INDIVIDUAL,
            name="Inactive Product",
            price=5.0,
            stock=5,
            is_active=False,
        )
        db.add(p)
        await db.flush()
        orchestrator = BotOrchestrator(db, _make_wa(), _make_ai(), _make_settings())
        text = await orchestrator._build_catalog_text()
        assert "Inactive Product" not in text

    @pytest.mark.asyncio
    async def test_catalog_hides_zero_stock(self, db):
        p = Product(
            category=ProductCategory.AI_TOOL,
            account_type=AccountType.INDIVIDUAL,
            name="Zero Stock Product",
            price=5.0,
            stock=0,
            is_active=True,
        )
        db.add(p)
        await db.flush()
        orchestrator = BotOrchestrator(db, _make_wa(), _make_ai(), _make_settings())
        text = await orchestrator._build_catalog_text()
        assert "Zero Stock Product" not in text

    @pytest.mark.asyncio
    async def test_catalog_shows_combo(self, db, sample_combo):
        orchestrator = BotOrchestrator(db, _make_wa(), _make_ai(), _make_settings())
        text = await orchestrator._build_catalog_text()
        assert "COMBO" in text
        assert sample_combo.name in text
