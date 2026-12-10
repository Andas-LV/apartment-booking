"""MOCK платёжного сервиса."""

import uuid

from fastapi import FastAPI, Header


def create_payment_mock() -> FastAPI:
    api = FastAPI(title="Payments (mock)")
    by_key: dict[str, dict] = {}

    @api.post("/payments", status_code=201)
    async def create(body: dict, idempotency_key: str = Header()):
        if idempotency_key not in by_key:
            payment_id = f"pay_{uuid.uuid4().hex[:16]}"
            by_key[idempotency_key] = {
                "id": payment_id,
                "checkout_url": f"https://pay.mock/checkout/{payment_id}",
            }
        return by_key[idempotency_key]

    return api
