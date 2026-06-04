"""
BotOrchestrator — connects AI provider, DB, rates, and WhatsApp client.

Flow per inbound message:
  1. Load/create Customer + Conversation
  2. Save inbound Message
  3. Build context (rates + catalog + payment data)
  4. Call DeepSeekProvider.chat()
  5. Save outbound Message
  6. Send via WhatsAppClient
  7. Update ConversationState if transition detected
  8. Notify admins on PAYMENT_PENDING transition
"""

import json
import re
from typing import List, Dict, Any

import structlog
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.entities import (
    Customer, Conversation, ConversationState, Message,
    Product, Combo, Order, OrderStatus,
)

log = structlog.get_logger(__name__)

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PAYMENT_KEYWORDS = [
    "pago movil", "pagomovil", "zelle", "binance", "zinli",
    "transferí", "transferi", "pagué", "pague", "mandé", "mande",
    "hice el pago", "realicé", "captura", "comprobante",
]
SUPPORT_KEYWORDS = [
    "hablar con", "soporte", "humano", "persona real",
    "no funciona", "problema con", "no puedo acceder",
    "error", "falla", "ayuda urgente",
]


class BotOrchestrator:
    def __init__(
        self,
        db: AsyncSession,
        wa_client,
        ai_provider,
        settings=None,
    ):
        self.db = db
        self.wa = wa_client
        self.ai = ai_provider
        if settings is None:
            from config import get_settings
            settings = get_settings()
        self._settings = settings

    async def handle_text(self, phone: str, text: str, message_id: str = "") -> None:
        customer = await self._get_or_create_customer(phone)
        if customer.is_blocked:
            log.info("blocked_customer", phone=phone)
            return

        conversation = await self._get_or_create_conversation(customer)
        await self._save_message(conversation.id, message_id, "inbound", "text", text)

        # Detect email in message → save to customer
        email_match = EMAIL_RE.search(text)
        if email_match and not customer.email:
            customer.email = email_match.group(0)
            await self.db.flush()
            log.info("customer_email_captured", phone=phone, email=customer.email)

        # Detect support escalation request
        lower_text = text.lower()
        if any(kw in lower_text for kw in SUPPORT_KEYWORDS):
            await self._escalate_to_support(customer, conversation, text)
            return

        # Detect payment intent (state transition)
        payment_intent = any(kw in lower_text for kw in PAYMENT_KEYWORDS)
        if payment_intent and conversation.state not in (
            ConversationState.PAYMENT_PENDING, ConversationState.CLOSED_WON
        ):
            conversation.state = ConversationState.PAYMENT_PENDING
            await self.db.flush()
            await self._notify_admins_payment_pending(customer, text)

        # Build AI context
        history = await self._load_history(conversation.id)
        system_prompt = await self._build_system_prompt()

        # Generate AI reply
        reply = await self.ai.chat(system_prompt, history + [{"direction": "inbound", "body": text}])

        await self._save_message(conversation.id, "", "outbound", "text", reply)
        await self.wa.send_message(phone, reply)

        # Update conversation state based on reply
        await self._update_state_from_reply(conversation, reply)

    async def handle_audio(self, phone: str, audio_url: str, message_id: str = "") -> None:
        customer = await self._get_or_create_customer(phone)
        if customer.is_blocked:
            return

        conversation = await self._get_or_create_conversation(customer)
        await self._save_message(conversation.id, message_id, "inbound", "audio", "", media_url=audio_url)

        # Download and transcribe
        audio_bytes = await self.wa.download_media(audio_url, self._settings.wasender_api_key)
        if not audio_bytes:
            await self.wa.send_message(phone, "No pude escuchar el audio 😅 ¿Puedes escribirme?")
            return

        try:
            from src.ai.transcription import TranscriptionService
            transcriber = TranscriptionService(self._settings)
            transcribed = await transcriber.transcribe(audio_bytes)
        except Exception as exc:
            log.warning("transcription_failed", error=str(exc))
            await self.wa.send_message(phone, "No entendí bien el audio, ¿me escribes? 🙏")
            return

        log.info("audio_transcribed", phone=phone, text=transcribed[:80])
        await self.handle_text(phone, transcribed, message_id)

    async def handle_image(self, phone: str, image_url: str, caption: str, message_id: str = "") -> None:
        customer = await self._get_or_create_customer(phone)
        if customer.is_blocked:
            return

        conversation = await self._get_or_create_conversation(customer)
        await self._save_message(conversation.id, message_id, "inbound", "image", caption, media_url=image_url)

        log.info("image_received", phone=phone)

        # Download and save locally
        image_bytes = await self.wa.download_media(image_url, self._settings.wasender_api_key)
        public_url = None
        if image_bytes:
            public_url = await self.wa.save_image_locally(image_bytes)

        # Update conversation state to PAYMENT_PENDING
        if conversation.state not in (ConversationState.PAYMENT_PENDING, ConversationState.CLOSED_WON):
            conversation.state = ConversationState.PAYMENT_PENDING
            await self.db.flush()

        # Acknowledge the client
        ack = "Recibido! Estoy verificando tu comprobante, en unos minuticos te confirmo 🙌"
        await self.wa.send_message(phone, ack)
        await self._save_message(conversation.id, "", "outbound", "text", ack)

        # Forward image + info to all admins
        pending = await self._get_pending_order(customer.id)
        order_info = f"Pedido #{pending.id} — ${pending.total_amount} USDT" if pending else "Sin orden registrada"
        caption_admin = (
            f"📸 COMPROBANTE DE PAGO\n"
            f"👤 Cliente: {phone}\n"
            f"📋 {order_info}\n"
            f"💬 Comentario: {caption or 'sin texto'}"
        )
        for admin_phone in self._settings.admin_phone_list:
            if public_url:
                await self.wa.send_image(admin_phone, public_url, caption_admin)
            else:
                await self.wa.send_message(admin_phone, caption_admin + "\n⚠️ (imagen no disponible)")
        log.info("image_forwarded_to_admins", phone=phone, has_image=bool(public_url))

    # ── Private helpers ──────────────────────────────────────────────────────

    async def _get_or_create_customer(self, phone: str) -> Customer:
        result = await self.db.execute(
            select(Customer).where(Customer.phone_number == phone)
        )
        customer = result.scalar_one_or_none()
        if not customer:
            customer = Customer(phone_number=phone)
            self.db.add(customer)
            await self.db.flush()
        return customer

    async def _get_or_create_conversation(self, customer: Customer) -> Conversation:
        result = await self.db.execute(
            select(Conversation)
            .where(
                Conversation.customer_id == customer.id,
                Conversation.state.notin_([
                    ConversationState.CLOSED_WON,
                    ConversationState.CLOSED_LOST,
                ])
            )
            .order_by(desc(Conversation.updated_at))
        )
        conv = result.scalar_one_or_none()
        if not conv:
            conv = Conversation(customer_id=customer.id, state=ConversationState.NEW)
            self.db.add(conv)
            await self.db.flush()
        return conv

    async def _save_message(
        self, conv_id: int, wa_msg_id: str, direction: str,
        msg_type: str, body: str, media_url: str = ""
    ) -> None:
        msg = Message(
            conversation_id=conv_id,
            whatsapp_message_id=wa_msg_id or None,
            direction=direction,
            message_type=msg_type,
            body=body or None,
            media_url=media_url or None,
        )
        self.db.add(msg)
        await self.db.flush()

    async def _load_history(self, conv_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        result = await self.db.execute(
            select(Message)
            .where(
                Message.conversation_id == conv_id,
                Message.message_type == "text",
                Message.body.isnot(None),
            )
            .order_by(desc(Message.timestamp))
            .limit(limit)
        )
        msgs = list(reversed(result.scalars().all()))
        return [{"direction": m.direction, "body": m.body} for m in msgs]

    async def _build_system_prompt(self) -> str:
        from src.bot.persona import get_full_system_prompt
        from src.utils.rates import get_rates_service

        rates = get_rates_service()
        snap = await rates.refresh_if_stale()
        catalog = await self._build_catalog_text()

        return get_full_system_prompt(
            tasa_bcv=snap.bcv,
            tasa_usdt=snap.usdt,
            tasa_eur=snap.eur,
            catalogo_en_vivo=catalog,
            pago_movil_phone=self._settings.pago_movil_phone,
            pago_movil_bank=self._settings.pago_movil_bank,
            pago_movil_cedula=self._settings.pago_movil_cedula,
            zelle_email=self._settings.zelle_email,
            binance_email=self._settings.binance_email,
            zinli_email=self._settings.zinli_email,
        )

    async def _build_catalog_text(self) -> str:
        result = await self.db.execute(
            select(Product).where(Product.is_active == True, Product.stock > 0)
        )
        products = result.scalars().all()

        combo_result = await self.db.execute(
            select(Combo).where(Combo.is_active == True)
        )
        combos = combo_result.scalars().all()

        lines = []
        for p in products:
            lines.append(f"• {p.name} — ${p.price} USDT ({p.duration_days} días) [Stock: {p.stock}]")
            if p.description:
                lines.append(f"  {p.description}")

        for c in combos:
            lines.append(f"• 🎁 COMBO: {c.name} — ${c.price} USDT ({c.duration_days} días)")
            if c.description:
                lines.append(f"  {c.description}")

        return "\n".join(lines) if lines else "Sin productos disponibles."

    async def _update_state_from_reply(self, conv: Conversation, reply: str) -> None:
        lower = reply.lower()
        if conv.state == ConversationState.NEW:
            conv.state = ConversationState.GREETED
        elif conv.state in (ConversationState.GREETED, ConversationState.BROWSING):
            if any(kw in lower for kw in ["$", "usdt", "precio", "cuesta"]):
                conv.state = ConversationState.PRODUCT_SHOWN
        elif conv.state == ConversationState.PRODUCT_SHOWN:
            if any(kw in lower for kw in ["pago movil", "zelle", "binance", "zinli"]):
                conv.state = ConversationState.PAYMENT_PENDING
        await self.db.flush()

    async def _notify_admins_payment_pending(self, customer: Customer, text: str) -> None:
        msg = (
            f"💰 PAGO PENDIENTE\n"
            f"👤 Cliente: {customer.phone_number}\n"
            f"📝 Mensaje: {text[:200]}\n"
            f"Usa /pendientes para ver los pedidos."
        )
        for admin_phone in self._settings.admin_phone_list:
            await self.wa.send_message(admin_phone, msg)

    async def _escalate_to_support(
        self, customer: Customer, conversation: Conversation, text: str
    ) -> None:
        conversation.state = ConversationState.SUPPORT
        await self.db.flush()

        reply = "Entendido, te conecto con el equipo de soporte ahorita mismo 🔧"
        await self.wa.send_message(customer.phone_number, reply)
        await self._save_message(conversation.id, "", "outbound", "text", reply)

        support_msg = (
            f"🆘 SOPORTE REQUERIDO\n"
            f"👤 Cliente: {customer.phone_number}\n"
            f"📝 Mensaje: {text[:300]}\n"
            f"El cliente necesita asistencia humana."
        )
        for admin_phone in self._settings.admin_phone_list:
            await self.wa.send_message(admin_phone, support_msg)

    async def _get_pending_order(self, customer_id: int) -> Order | None:
        result = await self.db.execute(
            select(Order)
            .where(Order.customer_id == customer_id, Order.status == OrderStatus.PENDING)
            .order_by(desc(Order.created_at))
        )
        return result.scalar_one_or_none()
