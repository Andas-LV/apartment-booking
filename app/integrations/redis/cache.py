"""Cache-aside. Версия в ключе позволяет сбросить все списки одним INCR."""

import json
import random
from collections.abc import Awaitable, Callable
from typing import Any

from redis.asyncio import Redis


class Cache:
    def __init__(self, redis: Redis):
        self.redis = redis

    async def get_or_set(
        self, namespace: str, key: str, loader: Callable[[], Awaitable[Any]], ttl: int = 60
    ) -> Any:
        version = await self.redis.get(f"cache-version:{namespace}") or "0"
        full_key = f"cache:{namespace}:{version!s}:{key}"
        if (hit := await self.redis.get(full_key)) is not None:
            return json.loads(hit)
        value = await loader()
        # jitter, чтобы ключи не протухали одновременно (cache stampede)
        await self.redis.set(
            full_key, json.dumps(value, default=str), ex=ttl + random.randint(0, 10)
        )
        return value

    async def invalidate(self, namespace: str) -> None:
        await self.redis.incr(f"cache-version:{namespace}")
