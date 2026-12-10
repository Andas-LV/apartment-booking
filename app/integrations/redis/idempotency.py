"""Idempotency-Key: повтор того же запроса возвращает тот же ответ."""

import hashlib
import json
from typing import Any

from redis.asyncio import Redis

from app.core.errors import Conflict, Unprocessable

TTL = 24 * 3600


class IdempotencyStore:
    def __init__(self, redis: Redis):
        self.redis = redis

    @staticmethod
    def fingerprint(body: dict[str, Any]) -> str:
        return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()

    async def begin(self, key: str, fingerprint: str) -> dict[str, Any] | None:
        """None — выполняем запрос. dict — уже выполняли, отдаём прошлый ответ."""
        record = {"fingerprint": fingerprint, "response": None}
        if await self.redis.set(f"idem:{key}", json.dumps(record), nx=True, ex=TTL):
            return None
        saved = json.loads(await self.redis.get(f"idem:{key}") or "{}")
        if saved.get("fingerprint") != fingerprint:
            raise Unprocessable("Этот Idempotency-Key уже использован с другим телом")
        if saved["response"] is None:
            raise Conflict("Такой запрос ещё обрабатывается")
        return saved["response"]

    async def complete(self, key: str, fingerprint: str, response: dict[str, Any]) -> None:
        record = {"fingerprint": fingerprint, "response": response}
        await self.redis.set(f"idem:{key}", json.dumps(record, default=str), ex=TTL)

    async def abort(self, key: str) -> None:
        await self.redis.delete(f"idem:{key}")
