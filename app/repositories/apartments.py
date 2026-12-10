from datetime import date
from typing import Any

from sqlalchemy import exists, func, literal_column, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from app.models import Apartment, BookingNight, Review
from app.repositories.base import BaseRepository
from app.schemas.apartment import ApartmentFilter


class ApartmentRepository(BaseRepository[Apartment]):
    model = Apartment

    async def search(self, f: ApartmentFilter) -> tuple[list[Apartment], int]:
        query = select(Apartment).where(Apartment.is_active)
        if f.q:  # @@ использует GIN-индекс и понимает русские словоформы
            query = query.where(
                Apartment.search_vector.bool_op("@@")(func.websearch_to_tsquery("russian", f.q))
            )
        if f.city:
            query = query.where(Apartment.city == f.city)
        if f.rooms:
            query = query.where(Apartment.rooms == f.rooms)
        if f.guests:
            query = query.where(Apartment.max_guests >= f.guests)
        if f.min_price is not None:
            query = query.where(Apartment.price_per_night >= f.min_price)
        if f.max_price is not None:
            query = query.where(Apartment.price_per_night <= f.max_price)
        if f.check_in and f.check_out:  # свободна = нет ни одной занятой ночи в диапазоне
            query = query.where(
                ~exists().where(
                    BookingNight.apartment_id == Apartment.id,
                    BookingNight.night >= f.check_in,
                    BookingNight.night < f.check_out,
                )
            )
        order = {
            "price": Apartment.price_per_night.asc(),
            "-price": Apartment.price_per_night.desc(),
            "newest": Apartment.id.desc(),
        }[f.sort]
        return await self.paginate(query.order_by(order, Apartment.id), f)

    async def with_photos(self, apartment_id: int) -> Apartment | None:
        return await self.session.scalar(
            select(Apartment)
            .options(selectinload(Apartment.photos))  # без N+1 и lazy load в async
            .where(Apartment.id == apartment_id)
        )

    async def lock(self, apartment_id: int) -> Apartment | None:
        """SELECT ... FOR UPDATE: вторая транзакция ждёт, пока первая не закончит."""
        return await self.session.scalar(
            select(Apartment).where(Apartment.id == apartment_id).with_for_update()
        )

    async def upsert_external(self, source: str, values: list[dict]) -> int:
        """INSERT ... ON CONFLICT DO UPDATE: один запрос, без гонок. Возвращает число новых."""
        statement = insert(Apartment).values([{**item, "source": source} for item in values])
        updatable = {key: statement.excluded[key] for key in values[0] if key != "external_id"}
        query: Any = statement.on_conflict_do_update(
            index_elements=["source", "external_id"], set_={**updatable, "updated_at": func.now()}
        ).returning(literal_column("(xmax = 0)"))  # true только у вставленных строк
        return sum((await self.session.scalars(query)).all())

    async def busy_nights(self, apartment_id: int, start: date, end: date) -> list[date]:
        rows = await self.session.scalars(
            select(BookingNight.night)
            .where(
                BookingNight.apartment_id == apartment_id,
                BookingNight.night >= start,
                BookingNight.night < end,
            )
            .order_by(BookingNight.night)
        )
        return list(rows)

    async def rating(self, apartment_id: int) -> float | None:
        average = await self.session.scalar(
            select(func.avg(Review.rating)).where(Review.apartment_id == apartment_id)
        )
        return float(average) if average is not None else None  # avg() в Postgres даёт Decimal
