"""MOCK Kafka: очереди в памяти, группы консьюмеров, повторы и DLQ."""

import logging
from collections import deque

from app.integrations.broker.base import Handler, Message

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


class InMemoryBroker:
    def __init__(self) -> None:
        self.subscribers: dict[str, dict[str, Handler]] = {}
        self.queue: deque[tuple[str, str, Message]] = deque()
        self.history: list[tuple[str, str, Message]] = []
        self.dlq: list[dict] = []

    def subscribe(self, topic: str, group: str, handler: Handler) -> None:
        self.subscribers.setdefault(topic, {})[group] = handler

    async def publish(self, topic: str, key: str, value: Message) -> None:
        self.queue.append((topic, key, value))
        self.history.append((topic, key, value))

    async def drain(self) -> None:
        """Доставить всё накопленное. Каждая группа получает каждое сообщение."""
        while self.queue:
            topic, _key, value = self.queue.popleft()
            for group, handler in self.subscribers.get(topic, {}).items():
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    try:
                        await handler(value)
                        break
                    except Exception as exc:
                        log.warning("%s/%s: попытка %s: %s", topic, group, attempt, exc)
                        if attempt == MAX_ATTEMPTS:
                            self.dlq.append(
                                {"topic": topic, "group": group, "error": str(exc), "value": value}
                            )

    async def start(self) -> None: ...

    async def stop(self) -> None: ...
