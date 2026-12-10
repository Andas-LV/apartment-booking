"""Настоящая Kafka (APP_MODE=real). В mock-режиме не используется."""

import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

from app.integrations.broker.base import Handler, Message

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


class KafkaBroker:
    def __init__(self, bootstrap: str):
        self.bootstrap = bootstrap
        self.subscriptions: list[tuple[str, str, Handler]] = []
        self.producer: AIOKafkaProducer | None = None
        self.tasks: list[asyncio.Task] = []

    def subscribe(self, topic: str, group: str, handler: Handler) -> None:
        self.subscriptions.append((topic, group, handler))

    async def start(self) -> None:
        self.producer = AIOKafkaProducer(bootstrap_servers=self.bootstrap, enable_idempotence=True)
        await self.producer.start()

    async def consume_forever(self) -> None:
        self.tasks = [asyncio.create_task(self._consume(*s)) for s in self.subscriptions]
        await asyncio.gather(*self.tasks)

    async def publish(self, topic: str, key: str, value: Message) -> None:
        assert self.producer, "start() не вызван"
        # одинаковый key -> одна партиция -> порядок событий одной брони сохраняется
        await self.producer.send_and_wait(topic, json.dumps(value).encode(), key=key.encode())

    async def _consume(self, topic: str, group: str, handler: Handler) -> None:
        consumer = AIOKafkaConsumer(
            topic, group_id=group, bootstrap_servers=self.bootstrap, enable_auto_commit=False
        )
        await consumer.start()
        try:
            async for record in consumer:
                message = json.loads(record.value)
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    try:
                        await handler(message)
                        break
                    except Exception:
                        log.exception("%s/%s: попытка %s", topic, group, attempt)
                        if attempt == MAX_ATTEMPTS:
                            await self.publish(f"{topic}.dlq", record.key.decode(), message)
                        else:
                            await asyncio.sleep(2**attempt)
                await consumer.commit()  # только после обработки: at-least-once
        finally:
            await consumer.stop()

    async def stop(self) -> None:
        for task in self.tasks:
            task.cancel()
        if self.producer:
            await self.producer.stop()
