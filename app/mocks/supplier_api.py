"""MOCK внешнего сервиса StayHub: маленький FastAPI, к которому ходим без сети."""

from datetime import date
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

PAGE_SIZE = 5
STREETS = ["Абая", "Достык", "Сатпаева", "Фурманова", "Толе би", "Кабанбай батыра"]
CITIES = ["Алматы", "Астана", "Шымкент"]

LISTINGS: list[dict[str, Any]] = [
    {
        "id": f"sh-{i:03}",
        "name": f"StayHub апартаменты №{i}",
        "about": "Квартира из внешнего сервиса",
        "location": {"city": CITIES[i % 3], "street": f"ул. {STREETS[i % 6]}, {10 + i}"},
        "bedrooms": 1 + i % 3,
        "capacity": 2 + i % 4,
        "nightly_price": {"amount": 14_000 + i * 1_500, "currency": "KZT"},
    }
    for i in range(1, 13)
]


class ReservationIn(BaseModel):
    listing_id: str
    date_from: date = Field(alias="from")
    date_to: date = Field(alias="to")


def create_supplier_mock() -> FastAPI:
    api = FastAPI(title="StayHub (mock)")
    reservations: dict[str, ReservationIn] = {}
    by_key: dict[str, str] = {}

    @api.get("/v1/listings")
    async def listings(page: int = 1, city: str | None = None):
        items = [x for x in LISTINGS if not city or x["location"]["city"] == city]
        chunk = items[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return {"items": chunk, "next_page": page + 1 if page * PAGE_SIZE < len(items) else None}

    @api.post("/v1/reservations", status_code=201)
    async def reserve(body: ReservationIn, idempotency_key: str = Header()):
        if idempotency_key in by_key:
            return {"reservation_id": by_key[idempotency_key]}
        for other in reservations.values():
            overlap = body.date_from < other.date_to and other.date_from < body.date_to
            if other.listing_id == body.listing_id and overlap:
                raise HTTPException(409, "dates are taken")
        reservation_id = f"res-{len(by_key) + 1}"
        reservations[reservation_id], by_key[idempotency_key] = body, reservation_id
        return {"reservation_id": reservation_id}

    @api.delete("/v1/reservations/{reservation_id}", status_code=204)
    async def cancel(reservation_id: str):
        reservations.pop(reservation_id, None)

    api.state.reservations = reservations
    return api
