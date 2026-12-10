from datetime import UTC, date, datetime

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


class BookingIn(BaseModel):
    apartment_id: int
    check_in: date
    check_out: date
    guests: int = Field(ge=1)

    @model_validator(mode="after")
    def check_dates(self):
        if self.check_in < datetime.now(UTC).date():
            raise ValueError("Дата заезда в прошлом")
        if not 1 <= (self.check_out - self.check_in).days <= 30:
            raise ValueError("Бронь от 1 до 30 ночей")
        return self


class BookingOut(ORMModel):
    id: int
    apartment_id: int
    check_in: date
    check_out: date
    guests: int
    total: int
    status: str
    expires_at: datetime
