from typing import Annotated

from fastapi import APIRouter, Header, Request

from app.api.deps import ContainerDep, PaymentDep
from app.core.errors import Unauthorized
from app.integrations.payments.gateway import verify_signature
from app.schemas.payment import PaymentWebhook

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/webhook")
async def webhook(
    request: Request,
    service: PaymentDep,
    container: ContainerDep,
    x_signature: Annotated[str, Header()],
):
    """Вызывает платёжный сервис, а не пользователь. Доверяем только подписи."""
    raw = await request.body()
    if not verify_signature(container.settings.webhook_secret, raw, x_signature):
        raise Unauthorized("Неверная подпись")
    event = PaymentWebhook.model_validate_json(raw)
    return {"result": await service.handle_webhook(event)}
