"""Настоящий PostgreSQL без Docker и установки: бинарники лежат в пакете pgserver.

Только для локальной разработки и тестов. В проде DATABASE_URL указывает на RDS и т.п.
"""

import asyncio
import logging
from pathlib import Path

import asyncpg


def _start(data_dir: Path) -> str:
    import pgserver  # импорт здесь: в production-образе этого пакета нет

    logging.getLogger("pgserver").setLevel(logging.WARNING)  # не шуметь при выходе

    data_dir.parent.mkdir(parents=True, exist_ok=True)
    # cleanup_mode="stop": сервер остановится вместе с последним использующим его процессом
    return pgserver.get_server(data_dir.resolve(), cleanup_mode="stop").get_uri()


async def ensure_database(admin_url: str, name: str, template: str = "template0") -> str:
    """Создаёт базу (всегда в UTF8, на Windows по умолчанию может быть WIN1251)."""
    connection = await asyncpg.connect(admin_url)
    try:
        if not await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name):
            options = (
                " ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C'" if template == "template0" else ""
            )
            await connection.execute(f'CREATE DATABASE "{name}" TEMPLATE "{template}"{options}')
    finally:
        await connection.close()
    return admin_url.rsplit("/", 1)[0] + f"/{name}"


def to_sqlalchemy_url(url: str) -> str:
    return url.replace("postgresql://", "postgresql+asyncpg://", 1)


async def start_embedded_postgres(data_dir: str, database: str = "booking") -> str:
    admin_url = await asyncio.to_thread(_start, Path(data_dir))
    return to_sqlalchemy_url(await ensure_database(admin_url, database))
