import httpx
import pytest

from app.core.errors import UpstreamError
from app.integrations.supplier.http import ResilientClient


def client_with(handler) -> ResilientClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://x")
    return ResilientClient(http, backoff=0)


async def test_retries_then_succeeds():
    calls = []

    def handler(_):
        calls.append(1)
        return httpx.Response(503 if len(calls) < 3 else 200)

    response = await client_with(handler).request("GET", "/")
    assert response.status_code == 200 and len(calls) == 3


async def test_circuit_breaker_opens():
    calls = []

    def handler(_):
        calls.append(1)
        raise httpx.ConnectTimeout("slow")

    client = client_with(handler)
    for _ in range(6):
        with pytest.raises(UpstreamError):
            await client.request("GET", "/")
    assert len(calls) == 5 * 3  # шестой вызов уже не пошёл в сеть
