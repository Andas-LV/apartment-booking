"""Запуск фоновых задач.

RUN_WORKERS=true: корутинами внутри API (удобно локально).
Иначе отдельным процессом `python -m app.workers.runner` (так в docker compose).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.container import Container
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.observability import setup_sentry
from app.workers.outbox_relay import relay_once
from app.workers.scheduler import expire_overdue, sync_suppliers

log = logging.getLogger(__name__)


async def every(seconds: float, job: Callable[[], Awaitable[object]]) -> None:
    while True:
        try:
            await job()
        except Exception:
            log.exception("Фоновая задача упала")  # цикл не должен умирать
        await asyncio.sleep(seconds)


def start_workers(container: Container) -> list[asyncio.Task]:
    async def pump() -> None:
        await relay_once(container)
        if drain := getattr(container.broker, "drain", None):
            await drain()

    consume = getattr(container.broker, "consume_forever", None)  # RabbitMQ и Kafka
    return [
        *([asyncio.create_task(consume())] if consume else []),
        asyncio.create_task(every(0.5, pump)),
        asyncio.create_task(every(30, lambda: expire_overdue(container))),
        asyncio.create_task(every(600, lambda: sync_suppliers(container))),
    ]


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_json)
    setup_sentry(settings)
    container = Container(settings)
    await container.start()
    tasks = start_workers(container)
    try:
        await asyncio.gather(*tasks)
    finally:
        await container.stop()


if __name__ == "__main__":
    asyncio.run(main())
