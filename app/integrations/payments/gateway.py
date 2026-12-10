"""Платёжный шлюз. Результат он присылает позже webhook-ом с HMAC-подписью."""

import hashlib
import hmac

from app.integrations.supplier.http import ResilientClient


def sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, body: bytes, signature: str) -> bool:
    return hmac.compare_digest(sign(secret, body), signature)  # сравнение без утечки по времени


class PaymentGateway:
    def __init__(self, http: ResilientClient):
        self.http = http

    async def create_payment(self, booking_id: int, amount: int, idempotency_key: str) -> dict:
        response = await self.http.request(
            "POST",
            "/payments",
            json={"order_id": booking_id, "amount": amount, "currency": "KZT"},
            headers={"Idempotency-Key": idempotency_key},
        )
        return response.json()
