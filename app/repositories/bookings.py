from datetime import datetime

from sqlalchemy import delete, select

from app.models import Booking, BookingNight, BookingStatus, Payment
from app.repositories.base import BaseRepository
from app.schemas.common import PageParams


class BookingRepository(BaseRepository[Booking]):
    model = Booking

    async def list_for(
        self, params: PageParams, user_id: int | None = None, status: str | None = None
    ) -> tuple[list[Booking], int]:
        query = select(Booking).order_by(Booking.id.desc())
        if user_id is not None:
            query = query.where(Booking.user_id == user_id)
        if status:
            query = query.where(Booking.status == status)
        return await self.paginate(query, params)

    async def lock(self, booking_id: int) -> Booking | None:
        return await self.session.scalar(
            select(Booking).where(Booking.id == booking_id).with_for_update()
        )

    async def release_nights(self, booking_id: int) -> None:
        await self.session.execute(
            delete(BookingNight).where(BookingNight.booking_id == booking_id)
        )

    async def overdue_ids(self, now: datetime, limit: int = 100) -> list[int]:
        rows = await self.session.scalars(
            select(Booking.id)
            .where(Booking.status == BookingStatus.pending_payment, Booking.expires_at < now)
            .limit(limit)
        )
        return list(rows)


class PaymentRepository(BaseRepository[Payment]):
    model = Payment

    async def by_provider_id(self, provider_id: str) -> Payment | None:
        return await self.session.scalar(
            select(Payment).where(Payment.provider_id == provider_id).with_for_update()
        )
