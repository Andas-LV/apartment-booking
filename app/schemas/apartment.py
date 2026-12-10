from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel, PageParams


class ApartmentFilter(PageParams):
    q: str | None = Field(None, max_length=100, description="Поиск по тексту")
    city: str | None = None
    rooms: int | None = Field(None, ge=1)
    guests: int | None = Field(None, ge=1)
    min_price: int | None = Field(None, ge=0)
    max_price: int | None = Field(None, ge=0)
    check_in: date | None = None
    check_out: date | None = None
    sort: Literal["price", "-price", "newest"] = "newest"

    @model_validator(mode="after")
    def dates_together(self):
        if (self.check_in is None) != (self.check_out is None):
            raise ValueError("check_in и check_out передаются вместе")
        if self.check_in and self.check_out and self.check_out <= self.check_in:
            raise ValueError("check_out должен быть позже check_in")
        return self


class ApartmentIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    city: str
    address: str
    rooms: int = Field(ge=1, le=20)
    max_guests: int = Field(ge=1, le=50)
    price_per_night: int = Field(gt=0)


class ApartmentOut(ORMModel):
    id: int
    source: str
    title: str
    description: str
    city: str
    address: str
    rooms: int
    max_guests: int
    price_per_night: int


class ApartmentDetail(ApartmentOut):
    photo_urls: list[str] = []
    rating: float | None = None


class Availability(BaseModel):
    apartment_id: int
    busy_nights: list[date]


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str = Field("", max_length=2000)


class ReviewOut(ORMModel):
    id: int
    user_id: int
    rating: int
    text: str
