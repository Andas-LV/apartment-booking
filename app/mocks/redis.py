"""MOCK Redis: всё в памяти процесса, Lua-скрипты тоже работают."""

import fakeredis


def build_fake_redis():
    return fakeredis.FakeAsyncRedis(decode_responses=True)
