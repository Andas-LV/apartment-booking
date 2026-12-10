"""Главный сценарий проекта: транзакция бронирования.

rate limit -> идемпотентность (api) -> Redis-лок -> резерв у поставщика ->
транзакция БД (бронь + ночи + outbox) -> при ошибке отменяем резерв (Saga).
"""

import logging
import uuid
from datetime import timedelta

from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import Conflict, NotFound, Unprocessable
from app.db.base import utcnow
from app.integrations.broker import topics
from app.integrations.redis.cache import Cache
from app.integrations.redis.locks import redis_lock
from app.integrations.supplier.base import BookingSupplier
from app.models import Apartment, Booking, BookingNight, BookingStatus, User
from app.repositories.apartments import ApartmentRepository
from app.repositories.bookings import BookingRepository
from app.repositories.outbox import OutboxRepository
from app.schemas.booking import BookingIn

log = logging.getLogger(__name__)


def event_payload(booking: Booking, email: str) -> dict:
    return {
        "booking_id": booking.id,
        "user_id": booking.user_id,
        "email": email,
        "apartment_id": booking.apartment_id,
        "total": booking.total,
        "status": booking.status,
    }


class BookingService:
    def __init__(
        self,
        session: AsyncSession,
        redis: Redis,
        supplier: BookingSupplier,
        cache: Cache,
        settings: Settings,
    ):
        self.session, self.redis, self.supplier = session, redis, supplier
        self.cache, self.settings = cache, settings
        self.apartments = ApartmentRepository(session)
        self.bookings = BookingRepository(session)
        self.outbox = OutboxRepository(session)

    async def create(self, user: User, data: BookingIn) -> Booking:
        email, user_id = user.email, user.id
        async with redis_lock(self.redis, f"apartment:{data.apartment_id}"):
            apartment = await self.apartments.get(data.apartment_id)
            if not apartment or not apartment.is_active:
                raise NotFound("Квартира не найдена")
            if data.guests > apartment.max_guests:
                raise Unprocessable(f"Максимум гостей: {apartment.max_guests}")
            if await self.apartments.busy_nights(apartment.id, data.check_in, data.check_out):
                raise Conflict("Эти даты уже заняты")
            # commit, а не rollback: rollback "протухает" объекты, и в async чтение полей падает
            await self.session.commit()  # не держим транзакцию, пока ждём внешний сервис

            supplier_ref = await self._reserve_external(apartment, data)
            try:
                booking = await self._save(user_id, email, data, supplier_ref)
            except Exception as exc:
                await self.session.rollback()
                if supplier_ref:  # компенсация: у поставщика не должно остаться "висящей" брони
                    await self.supplier.cancel(supplier_ref)
                if isinstance(exc, IntegrityError):
                    raise Conflict("Эти даты уже заняты") from exc
                raise
        await self.cache.invalidate("apartments")
        return booking

    async def _reserve_external(self, apartment: Apartment, data: BookingIn) -> str | None:
        if apartment.source != self.supplier.name or apartment.external_id is None:
            return None
        return await self.supplier.reserve(
            apartment.external_id, data.check_in, data.check_out, reference=uuid.uuid4().hex
        )

    async def _save(
        self, user_id: int, email: str, data: BookingIn, supplier_ref: str | None
    ) -> Booking:
        """Одна транзакция: или сохранится всё, или ничего."""
        async with self.session.begin():
            apartment = await self.apartments.lock(data.apartment_id)
            if apartment is None:
                raise NotFound("Квартира не найдена")
            nights = (data.check_out - data.check_in).days
            booking = Booking(
                user_id=user_id,
                apartment_id=apartment.id,
                check_in=data.check_in,
                check_out=data.check_out,
                guests=data.guests,
                total=apartment.price_per_night * nights,  # цену берём из БД, не от клиента
                supplier_ref=supplier_ref,
                expires_at=utcnow() + timedelta(seconds=self.settings.booking_ttl_sec),
                nights=[
                    BookingNight(apartment_id=apartment.id, night=data.check_in + timedelta(days=i))
                    for i in range(nights)
                ],
            )
            self.bookings.add(booking)
            await self.session.flush()  # получили id, но ещё не commit
            self.outbox.emit(topics.BOOKING_CREATED, str(booking.id), event_payload(booking, email))
        return booking

    async def get_for(self, booking_id: int, user: User) -> Booking:
        booking = await self.bookings.get(booking_id)
        if not booking or (booking.user_id != user.id and user.role != "admin"):
            raise NotFound("Бронь не найдена")  # чужая бронь = 404 (защита от IDOR)
        return booking

    async def cancel(self, booking_id: int, user: User) -> Booking:
        booking = await self.get_for(booking_id, user)
        email = user.email
        await self.session.commit()
        return await self.close(booking.id, BookingStatus.cancelled, email)

    async def close(self, booking_id: int, status: BookingStatus, email: str = "") -> Booking:
        """Отмена пользователем или истечение срока оплаты."""
        async with self.session.begin():
            booking = await self.bookings.lock(booking_id)
            if booking is None:
                raise NotFound("Бронь не найдена")
            allowed = {BookingStatus.pending_payment}
            if status == BookingStatus.cancelled:
                allowed.add(BookingStatus.confirmed)
            if booking.status not in allowed:
                raise Conflict(f"Нельзя перевести из статуса {booking.status}")
            booking.status = status
            await self.bookings.release_nights(booking.id)
            self.outbox.emit(
                topics.BOOKING_CANCELLED, str(booking.id), event_payload(booking, email)
            )
        if booking.supplier_ref:
            try:
                await self.supplier.cancel(booking.supplier_ref)
            except Exception:
                log.exception("Не отменили резерв %s, нужна сверка", booking.supplier_ref)
        await self.cache.invalidate("apartments")
        return booking
