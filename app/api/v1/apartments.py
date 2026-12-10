from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, UploadFile

from app.api.deps import ApartmentDep, CurrentUser, admin_only, rate_limit
from app.schemas.apartment import (
    ApartmentDetail,
    ApartmentFilter,
    ApartmentIn,
    ApartmentOut,
    Availability,
    ReviewIn,
    ReviewOut,
)
from app.schemas.common import Page, PageParams

router = APIRouter(prefix="/apartments", tags=["apartments"], dependencies=[Depends(rate_limit)])


@router.get("", response_model=Page[ApartmentOut])
async def search(filters: Annotated[ApartmentFilter, Query()], service: ApartmentDep):
    return await service.search(filters)


@router.post("", response_model=ApartmentOut, status_code=201, dependencies=[Depends(admin_only)])
async def create(body: ApartmentIn, service: ApartmentDep):
    return await service.create(body)


@router.get("/{apartment_id}", response_model=ApartmentDetail)
async def detail(apartment_id: int, service: ApartmentDep):
    return await service.detail(apartment_id)


@router.get("/{apartment_id}/availability", response_model=Availability)
async def availability(apartment_id: int, service: ApartmentDep, start: date | None = None):
    return await service.availability(apartment_id, start)


@router.post("/{apartment_id}/photos", status_code=201, dependencies=[Depends(admin_only)])
async def upload_photo(apartment_id: int, file: UploadFile, service: ApartmentDep):
    data = await file.read()
    url = await service.add_photo(apartment_id, data, file.content_type or "")
    return {"url": url}


@router.get("/{apartment_id}/reviews", response_model=Page[ReviewOut])
async def reviews(apartment_id: int, params: Annotated[PageParams, Query()], service: ApartmentDep):
    items, total = await service.reviews(apartment_id, params)
    return {"items": items, "total": total, "page": params.page, "size": params.size}


@router.post("/{apartment_id}/reviews", response_model=ReviewOut, status_code=201)
async def add_review(apartment_id: int, body: ReviewIn, user: CurrentUser, service: ApartmentDep):
    return await service.add_review(apartment_id, user, body)
