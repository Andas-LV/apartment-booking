"""Базовый HTTP-клиент: таймаут, повторы с backoff, учёт 429, circuit breaker."""

import asyncio
import logging
import random
import time

import httpx

from app.core.errors import Conflict, UpstreamError

log = logging.getLogger(__name__)


class CircuitBreaker:
    def __init__(self, threshold: int = 5, reset_after: float = 30.0):
        self.threshold, self.reset_after = threshold, reset_after
        self.failures = 0
        self.opened_at: float | None = None

    def check(self) -> None:
        if self.opened_at and time.monotonic() - self.opened_at < self.reset_after:
            raise UpstreamError("Поставщик временно отключён (circuit open)")

    def success(self) -> None:
        self.failures, self.opened_at = 0, None

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = time.monotonic()


class ResilientClient:
    def __init__(self, client: httpx.AsyncClient, attempts: int = 3, backoff: float = 0.2):
        self.client, self.attempts, self.backoff = client, attempts, backoff
        self.breaker = CircuitBreaker()

    async def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """Повторять можно только идемпотентное. Для POST передаём Idempotency-Key."""
        self.breaker.check()
        last_error: Exception | None = None
        for attempt in range(self.attempts):
            delay = self.backoff * 2**attempt + random.uniform(0, self.backoff)
            try:
                response = await self.client.request(method, url, **kwargs)
            except httpx.TransportError as exc:  # таймауты и сеть
                last_error = exc
            else:
                if response.status_code == 409:
                    raise Conflict("Поставщик: эти даты уже заняты")
                if response.status_code == 429:
                    delay = float(response.headers.get("Retry-After", delay))
                    last_error = UpstreamError("Поставщик: превышен лимит запросов")
                elif response.status_code >= 500:
                    last_error = UpstreamError(f"Поставщик вернул {response.status_code}")
                elif response.is_error:
                    raise UpstreamError(f"Поставщик вернул {response.status_code}")
                else:
                    self.breaker.success()
                    return response
            log.warning("%s %s: попытка %s не удалась: %r", method, url, attempt + 1, last_error)
            if attempt + 1 < self.attempts:
                await asyncio.sleep(min(delay, 5))
        self.breaker.failure()
        raise UpstreamError("Поставщик недоступен") from last_error

    async def close(self) -> None:
        await self.client.aclose()
