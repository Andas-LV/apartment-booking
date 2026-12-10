from sqlalchemy import Computed, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Apartment(TimestampMixin, Base):
    __tablename__ = "apartments"
    __table_args__ = (
        UniqueConstraint("source", "external_id"),  # повторная синхронизация не плодит дубли
        Index("ix_apartments_city_price", "city", "price_per_night"),
        Index("ix_apartments_search", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20), default="local")  # local | stayhub | osm
    external_id: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(80))
    address: Mapped[str] = mapped_column(String(200))
    rooms: Mapped[int]
    max_guests: Mapped[int]
    price_per_night: Mapped[int]  # тенге, целое: деньги не храним во float
    is_active: Mapped[bool] = mapped_column(default=True)
    # полнотекстовый поиск: Postgres сам пересчитывает колонку при изменении текста
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('russian', title || ' ' || description)", persisted=True),
        deferred=True,  # не тянуть в обычных SELECT
    )

    photos: Mapped[list["ApartmentPhoto"]] = relationship(cascade="all, delete-orphan")


class ApartmentPhoto(Base):
    __tablename__ = "apartment_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id", ondelete="CASCADE"))
    s3_key: Mapped[str] = mapped_column(String(255))


class Review(TimestampMixin, Base):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("apartment_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int]
    text: Mapped[str] = mapped_column(Text, default="")
