"""MOCK Turnstile: проходит любой токен, кроме "fail"."""

from urllib.parse import parse_qs

import httpx


def turnstile_mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        token = parse_qs(request.content.decode()).get("response", [""])[0]
        return httpx.Response(200, json={"success": token not in ("", "fail")})

    return httpx.MockTransport(handler)
