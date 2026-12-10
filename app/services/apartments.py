import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, Unprocessable
from app.integrations.aws.clients import AwsServices
from app.integrations.redis.cache import Cache
from app.models import Apartment, ApartmentPhoto, Review, User
from app.repositories.apartments import ApartmentRepository
from app.schemas.apartment import (
    ApartmentDetail,
    ApartmentFilter,
    ApartmentIn,
    ApartmentOut,
    Availability,
    ReviewIn,
)
from app.schemas.common import Page, PageParams

ALLOWED_IMAGES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class ApartmentService:
    def __init__(self, session: AsyncSession, cache: Cache, aws: AwsServices):
        self.session, self.cache, self.aws = session, cache, aws
        self.repo = ApartmentRepository(session)

    async def search(self, f: ApartmentFilter) -> dict:
        async def load() -> dict:
            items, total = await self.repo.search(f)
            return Page[ApartmentOut](
                items=[ApartmentOut.model_validate(a) for a in items],
                total=total,
                page=f.page,
                size=f.size,
            ).model_dump()

        return await self.cache.get_or_set("apartments", f.model_dump_json(), load)

    async def detail(self, apartment_id: int) -> ApartmentDetail:
        apartment = await self.repo.with_photos(apartment_id)
        if not apartment:
            raise NotFound("Квартира не найдена")
        detail = ApartmentDetail.model_validate(apartment)
        detail.photo_urls = [await self.aws.download_url(p.s3_key) for p in apartment.photos]
        detail.rating = await self.repo.rating(apartment_id)
        return detail

    async def create(self, data: ApartmentIn) -> Apartment:
        apartment = self.repo.add(Apartment(**data.model_dump()))
        await self.session.commit()
        await self.cache.invalidate("apartments")
        return apartment

    async def availability(
        self, apartment_id: int, start: date | None = None, days: int = 60
    ) -> Availability:
        if not await self.repo.get(apartment_id):
            raise NotFound("Квартира не найдена")
        start = start or datetime.now(UTC).date()
        busy = await self.repo.busy_nights(apartment_id, start, start + timedelta(days=days))
        return Availability(apartment_id=apartment_id, busy_nights=busy)

    async def add_photo(self, apartment_id: int, data: bytes, content_type: str) -> str:
        if not await self.repo.get(apartment_id):
            raise NotFound("Квартира не найдена")
        if content_type not in ALLOWED_IMAGES or len(data) > MAX_IMAGE_BYTES:
            raise Unprocessable("Нужен JPEG, PNG или WebP до 5 МБ")
        key = f"apartments/{apartment_id}/{uuid.uuid4().hex}.{ALLOWED_IMAGES[content_type]}"
        await self.aws.upload(key, data, content_type)
        self.session.add(ApartmentPhoto(apartment_id=apartment_id, s3_key=key))
        await self.session.commit()
        return await self.aws.download_url(key)

    async def reviews(self, apartment_id: int, params: PageParams) -> tuple[list[Review], int]:
        query = select(Review).where(Review.apartment_id == apartment_id).order_by(Review.id.desc())
        return await self.repo.paginate(query, params)  # type: ignore[return-value]

    async def add_review(self, apartment_id: int, user: User, data: ReviewIn) -> Review:
        if not await self.repo.get(apartment_id):
            raise NotFound("Квартира не найдена")
        review = Review(apartment_id=apartment_id, user_id=user.id, **data.model_dump())
        self.session.add(review)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            raise Conflict("Вы уже оставили отзыв") from exc
        return review
