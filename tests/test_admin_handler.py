"""Tests for admin command handler."""

import pytest
from unittest.mock import MagicMock

from src.bot.admin_handler import AdminHandler
from src.models.entities import Product, Customer, Order, OrderStatus, ProductCategory, AccountType


def _make_settings(admin_phones="584128503091,584264656373"):
    s = MagicMock()
    s.admin_phone_list = [p.strip() for p in admin_phones.split(",") if p.strip()]
    return s


class TestAdminIsAdmin:
    def test_admin_phone_recognized(self, db):
        handler = AdminHandler(db, _make_settings())
        assert handler.is_admin("584128503091") is True
        assert handler.is_admin("584264656373") is True

    def test_non_admin_rejected(self, db):
        handler = AdminHandler(db, _make_settings())
        assert handler.is_admin("584999999999") is False

    def test_phone_with_plus_prefix(self, db):
        handler = AdminHandler(db, _make_settings())
        assert handler.is_admin("+584128503091") is True

    def test_empty_admin_list(self, db):
        settings = MagicMock()
        settings.admin_phone_list = []
        handler = AdminHandler(db, settings)
        assert handler.is_admin("584128503091") is False


class TestAdminCommands:
    @pytest.mark.asyncio
    async def test_non_command_returns_none(self, db):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "hola")
        assert result is None

    @pytest.mark.asyncio
    async def test_ayuda_returns_help(self, db):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/ayuda")
        assert result is not None
        assert "/stock" in result
        assert "/pendientes" in result

    @pytest.mark.asyncio
    async def test_stock_empty(self, db):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/stock")
        assert result is not None
        assert "No hay" in result or "Inventario" in result

    @pytest.mark.asyncio
    async def test_stock_shows_products(self, db, sample_product):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/stock")
        assert sample_product.name in result

    @pytest.mark.asyncio
    async def test_pendientes_empty(self, db):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/pendientes")
        assert "No hay" in result

    @pytest.mark.asyncio
    async def test_pendientes_shows_orders(self, db, sample_customer):
        order = Order(customer_id=sample_customer.id, total_amount=10.0, status=OrderStatus.PENDING)
        db.add(order)
        await db.flush()
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/pendientes")
        assert str(order.id) in result

    @pytest.mark.asyncio
    async def test_activar_product(self, db, sample_product):
        sample_product.is_active = False
        await db.flush()
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", f"/activar {sample_product.id}")
        assert "activado" in result.lower()
        assert sample_product.is_active is True

    @pytest.mark.asyncio
    async def test_desactivar_product(self, db, sample_product):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", f"/desactivar {sample_product.id}")
        assert "desactivado" in result.lower()
        assert sample_product.is_active is False

    @pytest.mark.asyncio
    async def test_precio_update(self, db, sample_product):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", f"/precio {sample_product.id} 12.5")
        assert "12.5" in result
        assert sample_product.price == 12.5

    @pytest.mark.asyncio
    async def test_precio_invalid_args(self, db):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/precio notanumber bad")
        assert result is not None

    @pytest.mark.asyncio
    async def test_cancelar_order(self, db, sample_customer):
        order = Order(customer_id=sample_customer.id, total_amount=10.0, status=OrderStatus.PENDING)
        db.add(order)
        await db.flush()
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", f"/cancelar {order.id}")
        assert "cancelado" in result.lower()
        assert order.status == OrderStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_liberar_unblocks_customer(self, db, sample_customer):
        sample_customer.is_blocked = True
        await db.flush()
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", f"/liberar {sample_customer.phone_number}")
        assert "liberado" in result.lower()
        assert sample_customer.is_blocked is False

    @pytest.mark.asyncio
    async def test_bloquear_blocks_customer(self, db, sample_customer):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", f"/bloquear {sample_customer.phone_number}")
        assert "bloqueado" in result.lower()
        assert sample_customer.is_blocked is True

    @pytest.mark.asyncio
    async def test_unknown_command(self, db):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/comandodesconocido")
        assert result is not None
        assert "no reconocido" in result.lower()

    @pytest.mark.asyncio
    async def test_combos_empty(self, db):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/combos")
        assert "No hay" in result or "Combos" in result

    @pytest.mark.asyncio
    async def test_combos_shows_combo(self, db, sample_combo):
        handler = AdminHandler(db, _make_settings())
        result = await handler.handle("584128503091", "/combos")
        assert sample_combo.name in result
