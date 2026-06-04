"""Tests for ORM models and database operations."""

import pytest
import pytest_asyncio
from sqlalchemy import select

from src.models.entities import (
    Customer, Product, Combo, Order, OrderItem,
    Conversation, Message, ExchangeRate,
    ProductCategory, AccountType, ConversationState, OrderStatus,
)


class TestCustomer:
    @pytest.mark.asyncio
    async def test_create_customer(self, db):
        c = Customer(phone_number="584128001111", name="Test")
        db.add(c)
        await db.flush()
        assert c.id is not None
        assert c.is_blocked is False
        assert c.total_purchases == 0

    @pytest.mark.asyncio
    async def test_customer_phone_unique(self, db):
        db.add(Customer(phone_number="584128002222"))
        await db.flush()
        db.add(Customer(phone_number="584128002222"))
        with pytest.raises(Exception):
            await db.flush()

    @pytest.mark.asyncio
    async def test_customer_email_nullable(self, db):
        c = Customer(phone_number="584128003333")
        db.add(c)
        await db.flush()
        assert c.email is None


class TestProduct:
    @pytest.mark.asyncio
    async def test_create_product(self, db):
        p = Product(
            category=ProductCategory.AI_TOOL,
            account_type=AccountType.INDIVIDUAL,
            name="Test Product",
            price=10.0,
            stock=5,
        )
        db.add(p)
        await db.flush()
        assert p.id is not None
        assert p.is_active is True
        assert p.duration_days == 30

    @pytest.mark.asyncio
    async def test_product_defaults(self, db, sample_product):
        assert sample_product.is_active is True
        assert sample_product.stock == 5
        assert sample_product.price == 10.0

    @pytest.mark.asyncio
    async def test_product_category_enum(self, db):
        p = Product(
            category=ProductCategory.STREAMING,
            account_type=AccountType.SCREEN,
            name="Streaming Product",
            price=3.0,
        )
        db.add(p)
        await db.flush()
        assert p.category == ProductCategory.STREAMING


class TestCombo:
    @pytest.mark.asyncio
    async def test_create_combo(self, db, sample_product):
        combo = Combo(name="Test Combo", price=25.0, duration_days=365)
        combo.products.append(sample_product)
        db.add(combo)
        await db.flush()
        assert combo.id is not None
        assert len(combo.products) == 1

    @pytest.mark.asyncio
    async def test_combo_price_fixed(self, db, sample_combo):
        assert sample_combo.price == 25.0

    @pytest.mark.asyncio
    async def test_combo_has_products(self, db, sample_combo):
        assert len(sample_combo.products) == 1


class TestOrder:
    @pytest.mark.asyncio
    async def test_create_order(self, db, sample_customer):
        order = Order(
            customer_id=sample_customer.id,
            total_amount=10.0,
            status=OrderStatus.PENDING,
        )
        db.add(order)
        await db.flush()
        assert order.id is not None
        assert order.status == OrderStatus.PENDING

    @pytest.mark.asyncio
    async def test_order_status_transitions(self, db, sample_customer):
        order = Order(customer_id=sample_customer.id, total_amount=25.0)
        db.add(order)
        await db.flush()
        order.status = OrderStatus.PAYMENT_CONFIRMED
        await db.flush()
        assert order.status == OrderStatus.PAYMENT_CONFIRMED

    @pytest.mark.asyncio
    async def test_order_with_item(self, db, sample_customer, sample_product):
        order = Order(customer_id=sample_customer.id, total_amount=10.0)
        db.add(order)
        await db.flush()
        item = OrderItem(order_id=order.id, product_id=sample_product.id, unit_price=10.0)
        db.add(item)
        await db.flush()
        assert item.id is not None
        assert item.quantity == 1


class TestConversation:
    @pytest.mark.asyncio
    async def test_create_conversation(self, db, sample_customer):
        conv = Conversation(customer_id=sample_customer.id)
        db.add(conv)
        await db.flush()
        assert conv.id is not None
        assert conv.state == ConversationState.NEW

    @pytest.mark.asyncio
    async def test_conversation_state_transitions(self, db, sample_customer):
        conv = Conversation(customer_id=sample_customer.id, state=ConversationState.NEW)
        db.add(conv)
        await db.flush()
        conv.state = ConversationState.GREETED
        await db.flush()
        assert conv.state == ConversationState.GREETED

    @pytest.mark.asyncio
    async def test_conversation_all_states_valid(self, db, sample_customer):
        for state in ConversationState:
            conv = Conversation(customer_id=sample_customer.id, state=state)
            db.add(conv)
            await db.flush()
            assert conv.state == state


class TestMessage:
    @pytest.mark.asyncio
    async def test_create_message(self, db, sample_customer):
        conv = Conversation(customer_id=sample_customer.id)
        db.add(conv)
        await db.flush()
        msg = Message(
            conversation_id=conv.id,
            direction="inbound",
            message_type="text",
            body="Hola Valentina",
        )
        db.add(msg)
        await db.flush()
        assert msg.id is not None
        assert msg.direction == "inbound"

    @pytest.mark.asyncio
    async def test_message_with_media_url(self, db, sample_customer):
        conv = Conversation(customer_id=sample_customer.id)
        db.add(conv)
        await db.flush()
        msg = Message(
            conversation_id=conv.id,
            direction="inbound",
            message_type="image",
            media_url="https://example.com/image.jpg",
        )
        db.add(msg)
        await db.flush()
        assert msg.media_url == "https://example.com/image.jpg"


class TestExchangeRate:
    @pytest.mark.asyncio
    async def test_create_exchange_rate(self, db):
        rate = ExchangeRate(currency="BCV", rate=40.5, source="bcv.org.ve")
        db.add(rate)
        await db.flush()
        assert rate.id is not None
        assert rate.currency == "BCV"
        assert rate.rate == 40.5

    @pytest.mark.asyncio
    async def test_multiple_currencies(self, db):
        for currency, rate_val in [("BCV", 40.5), ("USDT", 41.0), ("EUR", 1.08)]:
            db.add(ExchangeRate(currency=currency, rate=rate_val))
        await db.flush()
        result = await db.execute(select(ExchangeRate))
        rates = result.scalars().all()
        assert len(rates) == 3
