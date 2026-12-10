"""Адаптер поставщика квартир: новый поставщик = новый класс с этими методами."""

from datetime import date
from typing import Protocol

from pydantic import BaseModel


class SupplierListing(BaseModel):
    external_id: str
    title: str
    description: str = ""
    city: str
    address: str
    rooms: int
    max_guests: int
    price_per_night: int


class ListingSource(Protocol):
    name: str

    async def fetch_listings(self, city: str | None = None) -> list[SupplierListing]: ...


class BookingSupplier(ListingSource, Protocol):
    async def reserve(
        self, external_id: str, check_in: date, check_out: date, reference: str
    ) -> str: ...
    async def cancel(self, reservation_id: str) -> None: ...
