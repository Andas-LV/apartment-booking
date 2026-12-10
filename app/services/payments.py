import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.db.base import utcnow
from app.integrations.broker import topics
from app.integrations.payments.gateway import PaymentGateway
from app.models import BookingStatus, Payment, PaymentStatus, User
from app.repositories.bookings import BookingRepository, PaymentRepository
from app.repositories.outbox import OutboxRepository
from app.schemas.payment import PaymentOut, PaymentWebhook
from app.services.bookings import event_payload

log = logging.getLogger(__name__)


class PaymentService:
    def __init__(self, session: AsyncSession, gateway: PaymentGateway):
        self.session, self.gateway = session, gateway
        self.bookings = BookingRepository(session)
        self.payments = PaymentRepository(session)
        self.outbox = OutboxRepository(session)

    async def start(self, booking_id: int, user: User) -> PaymentOut:
        booking = await self.bookings.get(booking_id)
        if not booking or booking.user_id != user.id:
            raise NotFound("Бронь не найдена")
        if booking.status != BookingStatus.pending_payment or booking.expires_at < utcnow():
            raise Conflict("Эту бронь уже нельзя оплатить")
        data = await self.gateway.create_payment(
            booking.id, booking.total, idempotency_key=f"booking-{booking.id}"
        )
        if not await self.payments.by_provider_id(data["id"]):
            self.payments.add(
                Payment(booking_id=booking.id, provider_id=data["id"], amount=booking.total)
            )
            await self.session.commit()
        return PaymentOut(
            payment_id=data["id"], checkout_url=data["checkout_url"], amount=booking.total
        )

    async def handle_webhook(self, event: PaymentWebhook) -> str:
        """Провайдер может прислать одно и то же несколько раз и с опозданием."""
        async with self.session.begin():
            payment = await self.payments.by_provider_id(event.payment_id)
            if payment is None:
                raise NotFound("Платёж не найден")
            if payment.status != PaymentStatus.created:
                return "duplicate"  # уже обработан
            booking = await self.bookings.lock(payment.booking_id)
            assert booking
            if event.status == "failed":
                payment.status = PaymentStatus.failed  # бронь живёт до expires_at, можно повторить
                return "failed"
            if booking.status != BookingStatus.pending_payment:
                payment.status = PaymentStatus.refund_required
                log.error("Оплата после закрытия брони %s: нужен возврат", booking.id)
                return "refund_required"
            payment.status = PaymentStatus.succeeded
            booking.status = BookingStatus.confirmed
            user = await self.session.get(User, booking.user_id)
            assert user
            email = user.email
            self.outbox.emit(
                topics.BOOKING_CONFIRMED, str(booking.id), event_payload(booking, email)
            )
        return "confirmed"
