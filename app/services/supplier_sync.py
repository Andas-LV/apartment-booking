"""Загрузка квартир из внешних источников в нашу БД."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.redis.cache import Cache
from app.integrations.supplier.base import ListingSource
from app.repositories.apartments import ApartmentRepository


class SupplierSyncService:
    def __init__(self, session: AsyncSession, cache: Cache):
        self.session, self.cache = session, cache
        self.apartments = ApartmentRepository(session)

    async def sync(self, source: ListingSource, city: str | None = None) -> dict[str, int]:
        listings = await source.fetch_listings(city)  # сначала сеть, потом транзакция
        if not listings:
            return {"created": 0, "updated": 0}
        values = [item.model_dump() for item in listings]
        created = await self.apartments.upsert_external(source.name, values)
        await self.session.commit()
        await self.cache.invalidate("apartments")
        return {"created": created, "updated": len(values) - created}
