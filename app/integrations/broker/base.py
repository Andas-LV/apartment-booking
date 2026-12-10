"""Контракт брокера. Protocol = interface из TypeScript."""

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

Message = dict[str, Any]
Handler = Callable[[Message], Awaitable[None]]


class Broker(Protocol):
    def subscribe(self, topic: str, group: str, handler: Handler) -> None: ...
    async def publish(self, topic: str, key: str, value: Message) -> None: ...
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
