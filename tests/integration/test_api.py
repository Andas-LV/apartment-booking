from datetime import date, timedelta

from starlette.testclient import TestClient

from app.main import create_app


async def test_list_filters_and_pagination(client):
    page = (await client.get("/api/v1/apartments", params={"size": 5})).json()
    assert page["total"] == 15 and len(page["items"]) == 5  # 3 своих + 12 из StayHub
    almaty = await client.get("/api/v1/apartments", params={"city": "Алматы", "max_price": 20000})
    assert all(a["price_per_night"] <= 20000 for a in almaty.json()["items"])


async def test_booked_apartment_leaves_search(client, user_headers, dates):
    before = (await client.get("/api/v1/apartments", params=dates)).json()["total"]
    await client.post(
        "/api/v1/bookings",
        json={"apartment_id": 1, "guests": 1, **dates},
        headers={**user_headers, "Idempotency-Key": "search-key-1"},
    )
    after = (await client.get("/api/v1/apartments", params=dates)).json()["total"]
    assert after == before - 1  # и кэш сбросился
    busy = (await client.get("/api/v1/apartments/1/availability")).json()["busy_nights"]
    start = date.fromisoformat(dates["check_in"])
    assert busy == [str(start + timedelta(days=i)) for i in range(3)]


async def test_auth_roles_and_refresh_rotation(client, user_headers):
    forbidden = await client.get("/api/v1/admin/bookings", headers=user_headers)
    assert forbidden.status_code == 403
    tokens = (
        await client.post(
            "/api/v1/auth/login", json={"email": "user@example.com", "password": "user12345"}
        )
    ).json()
    body = {"refresh_token": tokens["refresh_token"]}
    assert (await client.post("/api/v1/auth/refresh", json=body)).status_code == 200
    assert (await client.post("/api/v1/auth/refresh", json=body)).status_code == 401


async def test_photo_upload_and_review(client, admin_headers, user_headers):
    upload = await client.post(
        "/api/v1/apartments/1/photos",
        files={"file": ("a.png", b"\x89PNG fake", "image/png")},
        headers=admin_headers,
    )
    assert upload.status_code == 201, upload.text
    review = {"rating": 5, "text": "Отлично"}
    url = "/api/v1/apartments/1/reviews"
    assert (await client.post(url, json=review, headers=user_headers)).status_code == 201
    assert (await client.post(url, json=review, headers=user_headers)).status_code == 409
    detail = (await client.get("/api/v1/apartments/1")).json()
    assert detail["rating"] == 5 and len(detail["photo_urls"]) == 1
    assert (await client.get("/health/ready")).json() == {"db": "ok", "redis": "ok"}


def test_websocket_ready(settings):
    with TestClient(create_app(settings)) as http:
        token = http.post(
            "/api/v1/auth/login", json={"email": "user@example.com", "password": "user12345"}
        ).json()["access_token"]
        with http.websocket_connect("/api/v1/ws/bookings") as ws:
            ws.send_json({"token": token})
            assert ws.receive_json() == {"type": "ready"}
