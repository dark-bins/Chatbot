"""Shared pytest fixtures."""

import asyncio
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from src.models.database import Base
from src.models.entities import (
    Customer, Product, Combo, Order, OrderItem,
    Conversation, Message, ExchangeRate,
    ProductCategory, AccountType, ConversationState, OrderStatus,
)

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop_policy():
    return asyncio.DefaultEventLoopPolicy()


@pytest_asyncio.fixture
async def engine():
    eng = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture
async def db(engine) -> AsyncSession:
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def sample_customer(db) -> Customer:
    c = Customer(phone_number="584128503091", name="Test User")
    db.add(c)
    await db.flush()
    return c


@pytest_asyncio.fixture
async def sample_product(db) -> Product:
    p = Product(
        category=ProductCategory.AI_TOOL,
        account_type=AccountType.INDIVIDUAL,
        name="ChatGPT Plus (1 mes)",
        price=10.0,
        duration_days=30,
        stock=5,
        is_active=True,
    )
    db.add(p)
    await db.flush()
    return p


@pytest_asyncio.fixture
async def sample_combo(db, sample_product) -> Combo:
    c = Combo(name="Combo IA Total", price=25.0, duration_days=365, is_active=True)
    c.products.append(sample_product)
    db.add(c)
    await db.flush()
    return c
