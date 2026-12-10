"""Dependency injection. Depends = провайдеры и guards из Nest."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.container import Container
from app.core.errors import Forbidden, Unauthorized
from app.core.security import decode_token
from app.integrations.redis.rate_limit import check_rate_limit
from app.models import Role, User
from app.services.apartments import ApartmentService
from app.services.auth import AuthService
from app.services.bookings import BookingService
from app.services.payments import PaymentService

bearer = HTTPBearer(auto_error=False)


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


async def get_session(container: ContainerDep) -> AsyncIterator[AsyncSession]:
    async with container.db.session() as session:  # закроется после ответа
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def current_user(
    container: ContainerDep,
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if not credentials:
        raise Unauthorized("Нужен Bearer token")
    payload = decode_token(container.settings, credentials.credentials, "access")
    user = await session.get(User, int(payload["sub"]))
    await session.commit()  # закрываем читающую транзакцию
    if not user:
        raise Unauthorized("Пользователь не найден")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def admin_only(user: CurrentUser) -> User:
    if user.role != Role.admin:
        raise Forbidden("Только для администратора")
    return user


def client_ip(request: Request, container: Container) -> str:
    # за Cloudflare все запросы идут с его адресов, настоящий IP лежит в заголовке
    if container.settings.trust_cloudflare and (ip := request.headers.get("CF-Connecting-IP")):
        return ip
    return request.client.host if request.client else "unknown"


async def verify_captcha(request: Request, container: ContainerDep) -> None:
    if not container.settings.turnstile_required:
        return
    token = request.headers.get("CF-Turnstile-Response", "")
    if not await container.turnstile.verify(token, client_ip(request, container)):
        raise Forbidden("Проверка Turnstile не пройдена")


async def rate_limit(request: Request, container: ContainerDep) -> None:
    await check_rate_limit(
        container.redis, client_ip(request, container), container.settings.rate_limit_per_minute
    )


def auth_service(container: ContainerDep, session: SessionDep) -> AuthService:
    return AuthService(session, container.redis, container.settings)


def apartment_service(container: ContainerDep, session: SessionDep) -> ApartmentService:
    return ApartmentService(session, container.cache, container.aws)


def booking_service(container: ContainerDep, session: SessionDep) -> BookingService:
    return BookingService(
        session, container.redis, container.supplier, container.cache, container.settings
    )


def payment_service(container: ContainerDep, session: SessionDep) -> PaymentService:
    return PaymentService(session, container.payments)


AuthDep = Annotated[AuthService, Depends(auth_service)]
ApartmentDep = Annotated[ApartmentService, Depends(apartment_service)]
BookingDep = Annotated[BookingService, Depends(booking_service)]
PaymentDep = Annotated[PaymentService, Depends(payment_service)]
