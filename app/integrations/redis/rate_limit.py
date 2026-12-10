from redis.asyncio import Redis

from app.core.errors import TooManyRequests

# UPPER_CASE = константа. Lua выполняется внутри Redis атомарно: INCR и EXPIRE не разорвутся.
RATE_LIMIT_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return current
"""


async def check_rate_limit(redis: Redis, key: str, limit: int, window_sec: int = 60) -> None:
    count = await redis.eval(RATE_LIMIT_LUA, 1, f"rl:{key}", window_sec)
    if int(count) > limit:
        raise TooManyRequests("Слишком много запросов")
