"""Распределённый лок: SET NX PX, снимаем только свой."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.asyncio import Redis

from app.core.errors import Conflict

RELEASE_LUA = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""


@asynccontextmanager
async def redis_lock(redis: Redis, name: str, ttl_ms: int = 10_000) -> AsyncIterator[None]:
    key, token = f"lock:{name}", uuid.uuid4().hex
    if not await redis.set(key, token, nx=True, px=ttl_ms):
        raise Conflict("Объект сейчас бронирует кто-то другой, повторите")
    try:
        yield
    finally:
        await redis.eval(RELEASE_LUA, 1, key, token)
