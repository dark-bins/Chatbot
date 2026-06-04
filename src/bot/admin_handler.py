"""
Admin command handler.

Commands (prefix /):
  /ayuda        → list all commands
  /stock        → show all products with stock
  /precio <id> <monto>  → update product price
  /activar <id>         → enable product
  /desactivar <id>      → disable product
  /combos               → list combos
  /pendientes           → list PENDING orders
  /confirmar <order_id> → mark order PAYMENT_CONFIRMED + deliver
  /cancelar <order_id>  → cancel order
  /tasas                → show current exchange rates
  /tasas refresh        → force rate refresh
  /liberar <phone>      → unblock customer
  /bloquear <phone>     → block customer
"""

from typing import Optional

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.entities import (
    Customer, Order, OrderStatus, Product, Combo,
)

log = structlog.get_logger(__name__)

ADMIN_HELP = """\
📋 *Comandos de administración:*

*Inventario:*
/stock — ver productos con stock
/activar <id> — activar producto
/desactivar <id> — desactivar producto
/precio <id> <monto> — cambiar precio
/combos — ver combos

*Pedidos:*
/pendientes — pedidos sin confirmar
/confirmar <id> — confirmar pago y entregar
/cancelar <id> — cancelar pedido

*Tasas:*
/tasas — ver tasas actuales
/tasas refresh — actualizar tasas

*Clientes:*
/liberar <teléfono> — desbloquear cliente
/bloquear <teléfono> — bloquear cliente

/ayuda — este menú
"""


class AdminHandler:
    def __init__(self, db: AsyncSession, settings=None):
        self.db = db
        if settings is None:
            from config import get_settings
            settings = get_settings()
        self._settings = settings

    def is_admin(self, phone: str) -> bool:
        clean = phone.strip().lstrip("+")
        return clean in self._settings.admin_phone_list

    async def handle(self, phone: str, text: str) -> Optional[str]:
        """Returns response text or None if not an admin command."""
        if not text.startswith("/"):
            return None

        parts = text.strip().split()
        cmd = parts[0].lower()

        handlers = {
            "/ayuda": self._cmd_ayuda,
            "/stock": self._cmd_stock,
            "/combos": self._cmd_combos,
            "/pendientes": self._cmd_pendientes,
            "/tasas": self._cmd_tasas,
        }

        if cmd in handlers:
            return await handlers[cmd](parts)

        if cmd == "/precio" and len(parts) >= 3:
            return await self._cmd_precio(parts)
        if cmd == "/activar" and len(parts) >= 2:
            return await self._cmd_activar(parts[1], True)
        if cmd == "/desactivar" and len(parts) >= 2:
            return await self._cmd_activar(parts[1], False)
        if cmd == "/confirmar" and len(parts) >= 2:
            return await self._cmd_confirmar(parts[1])
        if cmd == "/cancelar" and len(parts) >= 2:
            return await self._cmd_cancelar(parts[1])
        if cmd == "/liberar" and len(parts) >= 2:
            return await self._cmd_liberar(parts[1], False)
        if cmd == "/bloquear" and len(parts) >= 2:
            return await self._cmd_liberar(parts[1], True)

        return f"Comando no reconocido: {cmd}\nUsa /ayuda para ver los disponibles."

    async def _cmd_ayuda(self, _parts) -> str:
        return ADMIN_HELP

    async def _cmd_stock(self, _parts) -> str:
        result = await self.db.execute(select(Product).order_by(Product.id))
        products = result.scalars().all()
        if not products:
            return "No hay productos registrados."
        lines = ["📦 *Inventario:*\n"]
        for p in products:
            status = "✅" if p.is_active else "❌"
            lines.append(f"{status} [{p.id}] {p.name} — ${p.price} USDT | Stock: {p.stock}")
        return "\n".join(lines)

    async def _cmd_combos(self, _parts) -> str:
        result = await self.db.execute(
            select(Combo).options(selectinload(Combo.products)).order_by(Combo.id)
        )
        combos = result.scalars().all()
        if not combos:
            return "No hay combos registrados."
        lines = ["🎁 *Combos:*\n"]
        for c in combos:
            status = "✅" if c.is_active else "❌"
            product_names = ", ".join(p.name for p in c.products)
            lines.append(f"{status} [{c.id}] {c.name} — ${c.price} USDT\n   Incluye: {product_names}")
        return "\n".join(lines)

    async def _cmd_pendientes(self, _parts) -> str:
        result = await self.db.execute(
            select(Order)
            .where(Order.status == OrderStatus.PENDING)
            .options(selectinload(Order.customer), selectinload(Order.items))
            .order_by(Order.created_at)
        )
        orders = result.scalars().all()
        if not orders:
            return "✅ No hay pedidos pendientes."
        lines = ["⏳ *Pedidos pendientes:*\n"]
        for o in orders:
            phone = o.customer.phone_number if o.customer else "?"
            lines.append(
                f"📋 Pedido #{o.id} | Cliente: {phone}\n"
                f"   Monto: ${o.total_amount} USDT | Método: {o.payment_method or 'no indicado'}\n"
                f"   Usa /confirmar {o.id} para aprobar"
            )
        return "\n\n".join(lines)

    async def _cmd_precio(self, parts) -> str:
        try:
            product_id = int(parts[1])
            new_price = float(parts[2])
        except (ValueError, IndexError):
            return "Uso: /precio <id> <monto_usdt>"
        product = await self.db.get(Product, product_id)
        if not product:
            return f"Producto #{product_id} no encontrado."
        old = product.price
        product.price = new_price
        await self.db.flush()
        return f"✅ Precio de '{product.name}' actualizado: ${old} → ${new_price} USDT"

    async def _cmd_activar(self, id_str: str, activate: bool) -> str:
        try:
            product_id = int(id_str)
        except ValueError:
            return "ID inválido."
        product = await self.db.get(Product, product_id)
        if not product:
            return f"Producto #{product_id} no encontrado."
        product.is_active = activate
        await self.db.flush()
        status = "activado ✅" if activate else "desactivado ❌"
        return f"Producto '{product.name}' {status}."

    async def _cmd_confirmar(self, id_str: str) -> str:
        try:
            order_id = int(id_str)
        except ValueError:
            return "ID inválido. Uso: /confirmar <id>"
        result = await self.db.execute(
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.customer), selectinload(Order.items).selectinload(
                Order.items.and_(True)  # avoid issue
            ))
        )
        order = result.scalar_one_or_none()
        if not order:
            return f"Pedido #{order_id} no encontrado."
        if order.status == OrderStatus.PAYMENT_CONFIRMED:
            return f"Pedido #{order_id} ya estaba confirmado."
        order.status = OrderStatus.PAYMENT_CONFIRMED
        await self.db.flush()
        phone = order.customer.phone_number if order.customer else "?"
        return (
            f"✅ Pedido #{order_id} confirmado.\n"
            f"Cliente: {phone} | Monto: ${order.total_amount} USDT\n"
            f"Procede a entregar las credenciales al cliente."
        )

    async def _cmd_cancelar(self, id_str: str) -> str:
        try:
            order_id = int(id_str)
        except ValueError:
            return "ID inválido."
        order = await self.db.get(Order, order_id)
        if not order:
            return f"Pedido #{order_id} no encontrado."
        order.status = OrderStatus.CANCELLED
        await self.db.flush()
        return f"❌ Pedido #{order_id} cancelado."

    async def _cmd_tasas(self, parts) -> str:
        from src.utils.rates import get_rates_service
        service = get_rates_service()
        if len(parts) >= 2 and parts[1].lower() == "refresh":
            snap = await service.refresh()
            return (
                f"🔄 Tasas actualizadas:\n"
                f"BCV: Bs {snap.bcv:,.2f}/$\n"
                f"USDT: Bs {snap.usdt:,.2f}/USDT\n"
                f"EUR: ${snap.eur:.4f}/€"
            )
        snap = await service.refresh_if_stale()
        return (
            f"💱 Tasas actuales:\n"
            f"BCV: Bs {snap.bcv:,.2f}/$\n"
            f"USDT: Bs {snap.usdt:,.2f}/USDT\n"
            f"EUR: ${snap.eur:.4f}/€"
        )

    async def _cmd_liberar(self, phone: str, block: bool) -> str:
        clean = phone.strip().lstrip("+")
        result = await self.db.execute(
            select(Customer).where(Customer.phone_number == clean)
        )
        customer = result.scalar_one_or_none()
        if not customer:
            return f"Cliente {clean} no encontrado."
        customer.is_blocked = block
        await self.db.flush()
        action = "bloqueado 🚫" if block else "liberado ✅"
        return f"Cliente {clean} {action}."
