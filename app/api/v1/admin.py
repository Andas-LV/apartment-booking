import asyncio
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends

from app.api.deps import BookingDep, ContainerDep, SessionDep, admin_only
from app.models import BookingStatus
from app.schemas.booking import BookingOut
from app.schemas.common import Page, PageParams
from app.services.supplier_sync import SupplierSyncService
from app.workers.tasks import build_bookings_report

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_only)])


@router.get("/bookings", response_model=Page[BookingOut])
async def all_bookings(
    service: BookingDep,
    params: Annotated[PageParams, Depends()],
    status: BookingStatus | None = None,
):
    items, total = await service.bookings.list_for(params, status=status)
    return {"items": items, "total": total, "page": params.page, "size": params.size}


@router.post("/sync/{source}")
async def sync(
    source: Literal["stayhub", "osm"],
    container: ContainerDep,
    session: SessionDep,
    city: str | None = None,
):
    """stayhub — mock. osm — настоящий запрос в OpenStreetMap (нужен интернет)."""
    adapter = container.supplier if source == "stayhub" else container.osm
    return await SupplierSyncService(session, container.cache).sync(adapter, city)


@router.get("/stats")
async def stats(container: ContainerDep):
    return await container.redis.hgetall("stats:bookings")


@router.post("/reports", status_code=202)
async def report(service: BookingDep, container: ContainerDep):
    """Ставит задачу Celery: CSV уйдёт в S3 / R2, ответ возвращаем сразу."""
    items, _ = await service.bookings.list_for(PageParams(page=1, size=100))
    rows = [
        BookingOut.model_validate(b).model_dump(
            mode="json", include={"id", "apartment_id", "check_in", "total", "status"}
        )
        for b in items
    ]
    key = f"reports/{uuid.uuid4().hex}.csv"
    settings = container.settings
    await asyncio.to_thread(  # публикация в брокер блокирующая
        build_bookings_report.delay, rows, key, settings.s3_bucket, settings.storage_provider
    )
    return {"key": key, "url": await container.aws.download_url(key)}
