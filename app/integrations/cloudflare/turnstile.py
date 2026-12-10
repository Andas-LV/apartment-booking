"""Cloudflare Turnstile: капча без картинок. Токен с фронта проверяется на сервере."""

import httpx

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


class Turnstile:
    def __init__(self, client: httpx.AsyncClient, secret: str):
        self.client, self.secret = client, secret

    async def verify(self, token: str, ip: str | None = None) -> bool:
        data = {"secret": self.secret, "response": token, **({"remoteip": ip} if ip else {})}
        response = await self.client.post(VERIFY_URL, data=data)
        return response.is_success and response.json().get("success") is True
