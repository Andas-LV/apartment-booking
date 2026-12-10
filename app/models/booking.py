from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class BookingStatus(StrEnum):
    pending_payment = "pending_payment"
    confirmed = "confirmed"
    cancelled = "cancelled"
    expired = "expired"


class Booking(TimestampMixin, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("check_out > check_in", name="dates"),
        # частичный индекс: планировщик ищет только неоплаченные, остальные в индекс не попадают
        Index(
            "ix_bookings_pending_expiry",
            "expires_at",
            postgresql_where=text("status = 'pending_payment'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    check_in: Mapped[date]
    check_out: Mapped[date]
    guests: Mapped[int]
    total: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default=BookingStatus.pending_payment)
    supplier_ref: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    nights: Mapped[list["BookingNight"]] = relationship(cascade="all, delete-orphan")


class BookingNight(Base):
    """Одна строка на занятую ночь.

    UNIQUE(apartment_id, night) — последняя линия защиты от двойной брони:
    даже если Redis-лок не сработал, вторая транзакция упадёт в самой БД.
    """

    __tablename__ = "booking_nights"
    __table_args__ = (UniqueConstraint("apartment_id", "night", name="uq_apartment_night"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"))
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"))
    night: Mapped[date]
