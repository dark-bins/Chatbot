"""SQLAlchemy ORM entities for the AppyFyStore AI subscriptions chatbot."""

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, ForeignKey,
    Integer, String, Text, Table,
)
from sqlalchemy.orm import relationship

from .database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Enumerations ───────────────────────────────────────────────────────────────

class ProductCategory(str, enum.Enum):
    AI_TOOL = "ai_tool"
    STREAMING = "streaming"
    CLOUD = "cloud"
    OTHER = "other"


class AccountType(str, enum.Enum):
    FULL = "full"
    SCREEN = "screen"
    INDIVIDUAL = "individual"
    FAMILY = "family"


class ConversationState(str, enum.Enum):
    NEW = "new"
    GREETED = "greeted"
    BROWSING = "browsing"
    PRODUCT_SHOWN = "product_shown"
    NEGOTIATING = "negotiating"
    PAYMENT_PENDING = "payment_pending"
    CLOSED_WON = "closed_won"
    CLOSED_LOST = "closed_lost"
    SUPPORT = "support"


class OrderStatus(str, enum.Enum):
    PENDING = "pending"
    PAYMENT_CONFIRMED = "payment_confirmed"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


# ── Association table for combo → products ───────────────────────────────────

combo_products = Table(
    "combo_products",
    Base.metadata,
    Column("combo_id", Integer, ForeignKey("combos.id"), primary_key=True),
    Column("product_id", Integer, ForeignKey("products.id"), primary_key=True),
)


# ── ORM Models ────────────────────────────────────────────────────────────────

class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    phone_number = Column(String(20), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=True)
    email = Column(String(200), nullable=True)
    country = Column(String(60), nullable=True)
    is_blocked = Column(Boolean, default=False)
    total_purchases = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    conversations = relationship("Conversation", back_populates="customer", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="customer", cascade="all, delete-orphan")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(Enum(ProductCategory), nullable=False, default=ProductCategory.AI_TOOL)
    account_type = Column(Enum(AccountType), nullable=False, default=AccountType.INDIVIDUAL)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=False)
    duration_days = Column(Integer, default=30)
    stock = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    credentials_json = Column(Text, nullable=True)  # encrypted JSON; filled on delivery
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    combos = relationship("Combo", secondary=combo_products, back_populates="products")
    order_items = relationship("OrderItem", back_populates="product")


class Combo(Base):
    __tablename__ = "combos"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=False)
    duration_days = Column(Integer, default=30)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=_now)

    products = relationship("Product", secondary=combo_products, back_populates="combos")
    order_items = relationship("OrderItem", back_populates="combo")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    status = Column(Enum(OrderStatus), default=OrderStatus.PENDING)
    total_amount = Column(Float, nullable=False)
    payment_method = Column(String(60), nullable=True)
    payment_reference = Column(String(120), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    combo_id = Column(Integer, ForeignKey("combos.id"), nullable=True)
    quantity = Column(Integer, default=1)
    unit_price = Column(Float, nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")
    combo = relationship("Combo", back_populates="order_items")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    state = Column(Enum(ConversationState), default=ConversationState.NEW)
    context_json = Column(Text, default="{}")
    started_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)

    customer = relationship("Customer", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    whatsapp_message_id = Column(String(100), nullable=True, index=True)
    direction = Column(String(10), nullable=False)  # "inbound" | "outbound"
    message_type = Column(String(20), default="text")
    body = Column(Text, nullable=True)
    media_url = Column(String(500), nullable=True)
    timestamp = Column(DateTime(timezone=True), default=_now)

    conversation = relationship("Conversation", back_populates="messages")


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    id = Column(Integer, primary_key=True, index=True)
    currency = Column(String(10), nullable=False, index=True)  # "BCV", "USDT", "EUR"
    rate = Column(Float, nullable=False)
    source = Column(String(60), nullable=True)
    fetched_at = Column(DateTime(timezone=True), default=_now)
