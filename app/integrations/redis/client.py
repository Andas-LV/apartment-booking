"""Настоящий Redis или fakeredis с тем же API."""

from redis.asyncio import Redis

from app.core.config import Settings


def build_redis(settings: Settings) -> Redis:
    if not settings.redis_url:
        from app.mocks.redis import build_fake_redis

        return build_fake_redis()
    return Redis.from_url(settings.redis_url, decode_responses=True)
