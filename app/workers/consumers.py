"""Консьюмеры событий. Каждый идемпотентен: одно сообщение может прийти дважды."""

import json
from collections.abc import Awaitable, Callable


def idempotent(redis, group: str, handler: Callable[[dict], Awaitable[None]]):
    """Декоратор-обёртка: пропускает уже обработанные event_id."""

    async def wrapper(message: dict) -> None:
        key = f"processed:{group}:{message['event_id']}"
        if not await redis.set(key, 1, nx=True, ex=7 * 24 * 3600):
            return
        try:
            await handler(message)
        except Exception:
            await redis.delete(key)  # иначе повтор будет пропущен
            raise

    return wrapper


def register_consumers(container, topics) -> None:
    aws, redis = container.aws, container.redis

    async def notify(message: dict) -> None:
        if message["email"]:
            await aws.send_email(
                message["email"],
                f"Бронь №{message['booking_id']}: {message['status']}",
                f"Сумма: {message['total']} ₸",
            )
        await aws.enqueue({"type": "push", **message})  # SQS: очередь для push-сервиса

    async def invoice(message: dict) -> None:
        body = json.dumps(message, ensure_ascii=False).encode()
        await aws.upload(f"invoices/{message['booking_id']}.json", body, "application/json")

    async def realtime(message: dict) -> None:
        await redis.publish(f"user:{message['user_id']}", json.dumps(message))  # -> WebSocket

    async def analytics(message: dict) -> None:
        await redis.hincrby("stats:bookings", message["status"], 1)

    def sub(topic: str, group: str, handler) -> None:
        container.broker.subscribe(topic, group, idempotent(redis, group, handler))

    for topic in topics.ALL:
        sub(topic, "realtime", realtime)
        sub(topic, "analytics", analytics)
        sub(topic, "notifications", notify)
    sub(topics.BOOKING_CONFIRMED, "invoices", invoice)
