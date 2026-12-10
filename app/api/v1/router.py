from fastapi import APIRouter

from app.api.v1 import admin, apartments, auth, bookings, payments, ws
from app.core.config import Settings


def build_api_router(settings: Settings) -> APIRouter:
    api = APIRouter(prefix="/api/v1")
    for module in (auth, apartments, bookings, payments, admin, ws):
        api.include_router(module.router)
    if settings.is_mock:  # в real-режиме этих ручек просто не существует
        from app.api.v1 import dev

        api.include_router(dev.router)
    return api
