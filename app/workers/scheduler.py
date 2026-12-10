"""Периодические задачи (аналог @nestjs/schedule)."""

import logging

from app.core.errors import Conflict
from app.db.base import utcnow
from app.models import BookingStatus, User
from app.repositories.bookings import BookingRepository
from app.services.bookings import BookingService
from app.services.supplier_sync import SupplierSyncService

log = logging.getLogger(__name__)


async def expire_overdue(container) -> int:
    """Не оплатили вовремя — освобождаем даты."""
    async with container.db.session() as session:
        ids = await BookingRepository(session).overdue_ids(utcnow())
    for booking_id in ids:
        async with container.db.session() as session:
            service = BookingService(
                session, container.redis, container.supplier, container.cache, container.settings
            )
            booking = await service.bookings.get(booking_id)
            assert booking
            user = await session.get(User, booking.user_id)
            assert user
            await session.commit()
            try:
                await service.close(booking_id, BookingStatus.expired, user.email)
            except Conflict:
                log.info("Бронь %s успели оплатить", booking_id)
    return len(ids)


async def sync_suppliers(container) -> dict:
    async with container.db.session() as session:
        return await SupplierSyncService(session, container.cache).sync(container.supplier)
