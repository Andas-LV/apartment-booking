import asyncio
import json

from app.integrations.payments.gateway import sign
from app.workers.outbox_relay import relay_once
from app.workers.scheduler import expire_overdue


def key(headers, value="key-00000001"):
    return {**headers, "Idempotency-Key": value}


async def book(client, headers, dates, apartment_id=1, idem="key-00000001"):
    body = {"apartment_id": apartment_id, "guests": 1, **dates}
    return await client.post("/api/v1/bookings", json=body, headers=key(headers, idem))


async def test_booking_payment_and_events(client, container, user_headers, dates):
    created = await book(client, user_headers, dates)
    assert created.status_code == 201, created.text
    booking = created.json()
    assert booking["status"] == "pending_payment"
    assert booking["total"] == 16_000 * 3

    payment = (
        await client.post(f"/api/v1/bookings/{booking['id']}/pay", headers=user_headers)
    ).json()
    raw = json.dumps({"payment_id": payment["payment_id"], "status": "succeeded"}).encode()
    signature = {"X-Signature": sign(container.settings.webhook_secret, raw)}
    first = await client.post("/api/v1/payments/webhook", content=raw, headers=signature)
    again = await client.post("/api/v1/payments/webhook", content=raw, headers=signature)
    assert first.json() == {"result": "confirmed"}
    assert again.json() == {"result": "duplicate"}

    assert await relay_once(container) == 2  # created + confirmed
    await container.broker.drain()
    assert container.broker.dlq == []
    stats = await container.redis.hgetall("stats:bookings")
    assert stats == {"pending_payment": "1", "confirmed": "1"}
    key_name = f"invoices/{booking['id']}.json"
    invoice = container.aws.s3.get_object(Bucket=container.settings.s3_bucket, Key=key_name)
    assert json.loads(invoice["Body"].read())["status"] == "confirmed"


async def test_webhook_with_bad_signature(client):
    response = await client.post(
        "/api/v1/payments/webhook", content=b"{}", headers={"X-Signature": "nope"}
    )
    assert response.status_code == 401


async def test_idempotency_returns_same_booking(client, user_headers, dates):
    first = await book(client, user_headers, dates)
    second = await book(client, user_headers, dates)
    assert first.json()["id"] == second.json()["id"]
    other = await book(client, user_headers, dates, apartment_id=2)  # тот же ключ, другое тело
    assert other.status_code == 422


async def test_same_dates_cannot_be_booked_twice(client, user_headers, admin_headers, dates):
    results = await asyncio.gather(
        book(client, user_headers, dates, idem="user-key-0001"),
        book(client, admin_headers, dates, idem="admin-key-0001"),
    )
    assert sorted(r.status_code for r in results) == [201, 409]


async def test_database_constraint_is_the_last_defence(client, container, user_headers, dates):
    """Даже если проверка и лок не сработали, UNIQUE в БД не даст продать ночь дважды."""
    await book(client, user_headers, dates)

    async def pretend_free(*_args):
        return []

    from app.repositories.apartments import ApartmentRepository

    original = ApartmentRepository.busy_nights
    ApartmentRepository.busy_nights = pretend_free
    try:
        response = await book(client, user_headers, dates, idem="key-00000002")
    finally:
        ApartmentRepository.busy_nights = original
    assert response.status_code == 409
    mine = await client.get("/api/v1/bookings", headers=user_headers)
    assert mine.json()["total"] == 1


async def test_external_apartment_reserves_and_cancels(client, container, user_headers, dates):
    found = await client.get("/api/v1/apartments", params={"sort": "price", "size": 100})
    external = next(a for a in found.json()["items"] if a["source"] == "stayhub")
    booking = (await book(client, user_headers, dates, apartment_id=external["id"])).json()
    reservations = container.supplier_mock.state.reservations
    assert len(reservations) == 1

    cancelled = await client.post(f"/api/v1/bookings/{booking['id']}/cancel", headers=user_headers)
    assert cancelled.json()["status"] == "cancelled"
    assert reservations == {}
    again = await book(client, user_headers, dates, apartment_id=external["id"], idem="key-0000009")
    assert again.status_code == 201  # даты снова свободны


async def test_unpaid_booking_expires(client, container, user_headers, dates):
    container.settings.booking_ttl_sec = -1
    booking = (await book(client, user_headers, dates)).json()
    assert await expire_overdue(container) == 1
    fresh = await client.get(f"/api/v1/bookings/{booking['id']}", headers=user_headers)
    assert fresh.json()["status"] == "expired"


async def test_foreign_booking_is_hidden(client, user_headers, admin_headers, dates):
    booking = (await book(client, admin_headers, dates)).json()
    response = await client.get(f"/api/v1/bookings/{booking['id']}", headers=user_headers)
    assert response.status_code == 404
