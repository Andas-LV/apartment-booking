import httpx
import pytest

from app.core.errors import UpstreamError
from app.integrations.supplier.http import ResilientClient
from app.integrations.supplier.openstreetmap import OpenStreetMapSource


def source(handler) -> OpenStreetMapSource:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OpenStreetMapSource(ResilientClient(http, attempts=1, backoff=0), "http://photon/api/")


async def test_maps_response_skips_nameless_and_duplicates():
    def handler(_request):
        named = {
            "osm_type": "N",
            "osm_id": 7,
            "name": "Apart One",
            "street": "Абая",
            "housenumber": "10",
        }
        nameless = {"osm_type": "N", "osm_id": 8}
        features = [{"properties": named}, {"properties": nameless}]
        return httpx.Response(200, json={"features": features})

    [listing] = await source(handler).fetch_listings("Алматы")  # три запроса, один объект
    assert (listing.external_id, listing.address) == ("node/7", "Абая 10")


async def test_not_json_is_upstream_error():
    with pytest.raises(UpstreamError):
        await source(lambda _: httpx.Response(200, text="<html>busy</html>")).fetch_listings()
