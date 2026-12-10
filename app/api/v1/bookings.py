from typing import Annotated

from fastapi import APIRouter, Depends, Header

from app.api.deps import (
    BookingDep,
    ContainerDep,
    CurrentUser,
    PaymentDep,
    rate_limit,
)
from app.models import BookingStatus
from app.schemas.booking import BookingIn, BookingOut
from app.schemas.common import Page, PageParams
from app.schemas.payment import PaymentOut

router = APIRouter(prefix="/bookings", tags=["bookings"], dependencies=[Depends(rate_limit)])


@router.post("", response_model=BookingOut, status_code=201)
async def create_booking(
    body: BookingIn,
    user: CurrentUser,
    service: BookingDep,
    container: ContainerDep,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=64)],
):
    key = f"{user.id}:{idempotency_key}"  # ключи разных пользователей не пересекаются
    fingerprint = container.idempotency.fingerprint(body.model_dump())
    if saved := await container.idempotency.begin(key, fingerprint):
        return saved
    try:
        booking = await service.create(user, body)
    except BaseException:  # включая отмену запроса
        await container.idempotency.abort(key)
        raise
    response = BookingOut.model_validate(booking).model_dump(mode="json")
    await container.idempotency.complete(key, fingerprint, response)
    return response


@router.get("", response_model=Page[BookingOut])
async def my_bookings(
    user: CurrentUser,
    service: BookingDep,
    params: Annotated[PageParams, Depends()],
    status: BookingStatus | None = None,
):
    items, total = await service.bookings.list_for(params, user_id=user.id, status=status)
    return {"items": items, "total": total, "page": params.page, "size": params.size}


@router.get("/{booking_id}", response_model=BookingOut)
async def get_booking(booking_id: int, user: CurrentUser, service: BookingDep):
    return await service.get_for(booking_id, user)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
async def cancel_booking(booking_id: int, user: CurrentUser, service: BookingDep):
    return await service.cancel(booking_id, user)


@router.post("/{booking_id}/pay", response_model=PaymentOut)
async def pay(booking_id: int, user: CurrentUser, service: PaymentDep):
    return await service.start(booking_id, user)
