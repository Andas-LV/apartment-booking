"""Фикстуры pytest (вместо beforeEach). Тесты идут на настоящем PostgreSQL.

Один раз за прогон применяются миграции в базу-шаблон, а каждый тест получает её копию:
это быстро и тесты не влияют друг на друга. В CI можно задать TEST_DATABASE_URL.
"""

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta

import asyncpg
import httpx
import pytest

# тесты не должны трогать настоящие сервисы из вашего .env (переменные окружения главнее файла)
os.environ.update(
    SENTRY_DSN="",
    BROKER="memory",
    REDIS_URL="",
    STORAGE_PROVIDER="aws",
    DATABASE_URL="",
    S3_BUCKET="apartments-media",
    S3_PREFIX="",
    R2_ACCESS_KEY_ID="",
    R2_SECRET_ACCESS_KEY="",
)

from app.core.config import Settings
from app.db.embedded import ensure_database, start_embedded_postgres, to_sqlalchemy_url
from app.db.migrate import upgrade_to_head
from app.main import create_app


@pytest.fixture(scope="session")
def postgres(tmp_path_factory):
    """Возвращает (адрес служебной базы, имя шаблона)."""

    async def prepare() -> tuple[str, str]:
        external = os.getenv("TEST_DATABASE_URL")
        if external:
            admin = external.replace("+asyncpg", "")
        else:
            url = await start_embedded_postgres(str(tmp_path_factory.mktemp("pg")), "postgres")
            admin = url.replace("+asyncpg", "")
        template = f"template_{uuid.uuid4().hex[:8]}"
        url = await ensure_database(admin, template)
        await upgrade_to_head(to_sqlalchemy_url(url))
        return admin, template

    return asyncio.run(prepare())


@pytest.fixture
async def database_url(postgres):
    admin, template = postgres
    name = f"test_{uuid.uuid4().hex[:8]}"
    url = await ensure_database(admin, name, template=template)
    yield to_sqlalchemy_url(url)
    connection = await asyncpg.connect(admin)
    await connection.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
    await connection.close()


@pytest.fixture
def settings(database_url) -> Settings:
    return Settings(
        _env_file=None,
        app_mode="mock",
        database_url=database_url,
        run_workers=False,  # в тестах воркеры запускаем руками
        rate_limit_per_minute=1000,
    )


@pytest.fixture
async def app(settings):
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
def container(app):
    return app.state.container


async def _login(client, email, password) -> dict:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def user_headers(client):
    return await _login(client, "user@example.com", "user12345")


@pytest.fixture
async def admin_headers(client):
    return await _login(client, "admin@example.com", "admin12345")


@pytest.fixture
def dates():
    start = datetime.now(UTC).date() + timedelta(days=10)
    return {"check_in": str(start), "check_out": str(start + timedelta(days=3))}
