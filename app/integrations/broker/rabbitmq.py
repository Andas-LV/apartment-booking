"""RabbitMQ (BROKER=rabbitmq, APP_MODE=real). Тот же контракт, что у Kafka."""

import asyncio
import json
import logging

import aio_pika

from app.integrations.broker.base import Handler, Message

log = logging.getLogger(__name__)
EXCHANGE, DEAD_LETTERS = "booking.events", "booking.dlx"


class RabbitBroker:
    def __init__(self, url: str):
        self.url = url
        self.subscriptions: list[tuple[str, str, Handler]] = []
        self.connection: aio_pika.abc.AbstractRobustConnection | None = None
        self.exchange: aio_pika.abc.AbstractExchange | None = None
        self.queues: list[tuple[aio_pika.abc.AbstractQueue, Handler]] = []

    def subscribe(self, topic: str, group: str, handler: Handler) -> None:
        self.subscriptions.append((topic, group, handler))

    async def start(self) -> None:
        self.connection = await aio_pika.connect_robust(self.url)  # сам переподключается
        channel = await self.connection.channel(publisher_confirms=True)
        await channel.set_qos(prefetch_count=20)
        self.exchange = await channel.declare_exchange(
            EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True
        )
        self.channel = channel
        await self._declare_queues()

    async def publish(self, topic: str, key: str, value: Message) -> None:
        assert self.exchange, "start() не вызван"
        message = aio_pika.Message(
            json.dumps(value).encode(),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=value.get("event_id"),
            headers={"key": key},
        )
        await self.exchange.publish(message, routing_key=topic)

    async def _declare_queues(self) -> None:
        assert self.exchange
        dlx = await self.channel.declare_exchange(DEAD_LETTERS, durable=True)
        dead = await self.channel.declare_queue(DEAD_LETTERS, durable=True)
        await dead.bind(dlx, routing_key=DEAD_LETTERS)
        for topic, group, handler in self.subscriptions:
            queue = await self.channel.declare_queue(
                f"{group}.{topic}",
                durable=True,
                arguments={
                    "x-queue-type": "quorum",
                    "x-delivery-limit": 3,  # после трёх повторов уходит в DLQ
                    "x-dead-letter-exchange": DEAD_LETTERS,
                    "x-dead-letter-routing-key": DEAD_LETTERS,
                },
            )
            await queue.bind(self.exchange, routing_key=topic)
            self.queues.append((queue, handler))

    async def consume_forever(self) -> None:
        for queue, handler in self.queues:
            await queue.consume(self._wrap(handler))
        await asyncio.Future()  # работаем, пока не отменят

    def _wrap(self, handler: Handler):
        async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            try:
                await handler(json.loads(message.body))
            except Exception:
                log.exception("Не обработали %s", message.routing_key)
                await message.nack(requeue=True)
            else:
                await message.ack()  # подтверждаем только после обработки

        return on_message

    async def stop(self) -> None:
        if self.connection:
            await self.connection.close()
