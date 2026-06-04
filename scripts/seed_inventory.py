"""
Seed initial inventory: ChatGPT Plus, Gemini Pro, Combo IA Total.

Usage:
  python scripts/seed_inventory.py
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def seed():
    from src.models.database import AsyncSessionLocal, init_db
    from src.models.entities import Product, Combo, ProductCategory, AccountType
    from sqlalchemy import select

    await init_db()

    async with AsyncSessionLocal() as db:
        # Check if already seeded
        result = await db.execute(select(Product))
        if result.scalars().first():
            print("Inventory already seeded. Skipping.")
            return

        # ChatGPT Plus
        chatgpt = Product(
            category=ProductCategory.AI_TOOL,
            account_type=AccountType.INDIVIDUAL,
            name="ChatGPT Plus (1 mes)",
            description=(
                "Acceso completo a GPT-4o • Generación de imágenes con DALL-E 3 "
                "• Navegación web en tiempo real • Análisis de documentos y código "
                "• Sin límite de mensajes"
            ),
            price=10.0,
            duration_days=30,
            stock=10,
            is_active=True,
        )

        # Gemini Pro
        gemini = Product(
            category=ProductCategory.AI_TOOL,
            account_type=AccountType.INDIVIDUAL,
            name="Gemini Pro (12 meses + 5TB)",
            description=(
                "Gemini Advanced (el más potente de Google) • 5TB Google One "
                "• 12 meses de acceso completo • Integración Google Workspace "
                "• Equivale a $1.40/mes"
            ),
            price=17.0,
            duration_days=365,
            stock=10,
            is_active=True,
        )

        db.add(chatgpt)
        db.add(gemini)
        await db.flush()

        # Combo IA Total
        combo = Combo(
            name="Combo IA Total",
            description=(
                "ChatGPT Plus (1 mes) + Gemini Pro (12 meses + 5TB). "
                "La dupla perfecta para trabajo y creatividad. Ahorra $12."
            ),
            price=25.0,
            duration_days=365,
            is_active=True,
        )
        combo.products.append(chatgpt)
        combo.products.append(gemini)
        db.add(combo)

        await db.commit()
        print("✅ Inventory seeded:")
        print(f"  - {chatgpt.name} — ${chatgpt.price} USDT (stock: {chatgpt.stock})")
        print(f"  - {gemini.name} — ${gemini.price} USDT (stock: {gemini.stock})")
        print(f"  - COMBO: {combo.name} — ${combo.price} USDT")


if __name__ == "__main__":
    asyncio.run(seed())
