import httpx
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.db.base import Base
from app.main import create_app


async def test_migration_matches_models(container):
    def diff(connection):
        context = MigrationContext.configure(connection)
        return compare_metadata(context, Base.metadata)

    async with container.db.engine.connect() as connection:
        assert await connection.run_sync(diff) == []


async def test_full_text_search_understands_word_forms(client, admin_headers):
    body = {
        "title": "Квартира у парка",
        "description": "Просторные балконы",
        "city": "Алматы",
        "address": "ул. Сатпаева, 1",
        "rooms": 2,
        "max_guests": 3,
        "price_per_night": 30000,
    }
    await client.post("/api/v1/apartments", json=body, headers=admin_headers)
    found = (await client.get("/api/v1/apartments", params={"q": "балкон"})).json()
    assert [a["title"] for a in found["items"]] == ["Квартира у парка"]


async def test_supplier_sync_is_an_upsert(client, admin_headers):
    response = await client.post("/api/v1/admin/sync/stayhub", headers=admin_headers)
    assert response.json() == {"created": 0, "updated": 12}


async def test_report_task_writes_csv(client, container, admin_headers, user_headers, dates):
    await client.post(
        "/api/v1/bookings",
        json={"apartment_id": 1, "guests": 1, **dates},
        headers={**user_headers, "Idempotency-Key": "report-key-1"},
    )
    response = await client.post("/api/v1/admin/reports", headers=admin_headers)
    assert response.status_code == 202
    key = response.json()["key"]
    body = container.aws.s3.get_object(Bucket=container.settings.s3_bucket, Key=key)["Body"]
    assert "pending_payment" in body.read().decode("utf-8-sig")


async def test_cloudflare_r2_and_turnstile(settings):
    settings.storage_provider = "r2"
    settings.turnstile_required = True
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            user = {"email": "new@example.com", "full_name": "Новый", "password": "password123"}
            bad = await http.post(
                "/api/v1/auth/register", json=user, headers={"CF-Turnstile-Response": "fail"}
            )
            good = await http.post(
                "/api/v1/auth/register", json=user, headers={"CF-Turnstile-Response": "token"}
            )
            assert (bad.status_code, good.status_code) == (403, 201)
        aws = app.state.container.aws
        assert "r2.cloudflarestorage.com" in aws.s3.meta.endpoint_url
        await aws.upload("check.txt", b"ok", "text/plain")
        assert "X-Amz-Signature" in await aws.download_url("check.txt")  # SigV4
        stored = aws.s3.get_object(Bucket=settings.s3_bucket, Key="check.txt")
        assert stored["Body"].read() == b"ok"
