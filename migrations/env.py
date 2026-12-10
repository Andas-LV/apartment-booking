"""Alembic = миграции TypeORM/Prisma."""
import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app import models  # noqa: F401  (регистрирует таблицы)
from app.core.config import get_settings
from app.db.base import Base
from app.db.embedded import start_embedded_postgres


def run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def main():
    url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url
    if not url:  # локально без своей БД берём встроенный PostgreSQL
        url = await start_embedded_postgres(get_settings().pg_data_dir)
    engine = create_async_engine(url)
    async with engine.connect() as connection:
        await connection.run_sync(run)
    await engine.dispose()


asyncio.run(main())
