"""Помощники только для mock-режима: изображаем действия внешних систем."""

from fastapi import APIRouter

from app.api.deps import ContainerDep, PaymentDep
from app.schemas.payment import PaymentWebhook

router = APIRouter(prefix="/dev", tags=["dev (только mock)"])


@router.post("/payments/{payment_id}/{status}")
async def simulate_payment(payment_id: str, status: str, service: PaymentDep):
    event = PaymentWebhook.model_validate({"payment_id": payment_id, "status": status})
    return {"result": await service.handle_webhook(event)}


@router.get("/events")
async def events(container: ContainerDep):
    """Что прошло через брокер и что упало в DLQ."""
    broker = container.broker
    if not hasattr(broker, "history"):  # настоящий брокер: смотрите его панель
        return {"published": [], "dlq": [], "note": "RabbitMQ: http://localhost:15672"}
    return {
        "published": [{"topic": t, "key": k, "value": v} for t, k, v in broker.history[-50:]],
        "dlq": broker.dlq,
    }
