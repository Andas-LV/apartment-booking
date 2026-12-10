"""Адаптер выдуманного агрегатора StayHub."""

from datetime import date

from app.integrations.supplier.base import SupplierListing
from app.integrations.supplier.http import ResilientClient


class StayHubSupplier:
    name = "stayhub"

    def __init__(self, http: ResilientClient):
        self.http = http

    async def fetch_listings(self, city: str | None = None) -> list[SupplierListing]:
        listings: list[SupplierListing] = []
        page: int | None = 1
        while page:  # их API отдаёт страницами
            params = {"page": page, **({"city": city} if city else {})}
            data = (await self.http.request("GET", "/v1/listings", params=params)).json()
            listings += [
                SupplierListing(  # переводим чужой формат в наш
                    external_id=item["id"],
                    title=item["name"],
                    description=item.get("about", ""),
                    city=item["location"]["city"],
                    address=item["location"]["street"],
                    rooms=item["bedrooms"],
                    max_guests=item["capacity"],
                    price_per_night=item["nightly_price"]["amount"],
                )
                for item in data["items"]
            ]
            page = data["next_page"]
        return listings

    async def reserve(
        self, external_id: str, check_in: date, check_out: date, reference: str
    ) -> str:
        response = await self.http.request(
            "POST",
            "/v1/reservations",
            json={"listing_id": external_id, "from": str(check_in), "to": str(check_out)},
            headers={"Idempotency-Key": reference},
        )
        return response.json()["reservation_id"]

    async def cancel(self, reservation_id: str) -> None:
        await self.http.request("DELETE", f"/v1/reservations/{reservation_id}")
