"""Настоящий внешний сервис без ключа: данные OpenStreetMap через поиск Photon (komoot).

Даёт реальные названия и адреса апартаментов, хостелов и гостевых домов,
но НЕ цены и не бронирование, поэтому цена и вместимость здесь подставные.
Вызывается только вручную админом: сервер бесплатный и общий.
"""

from app.core.errors import Unprocessable, UpstreamError
from app.integrations.supplier.base import SupplierListing
from app.integrations.supplier.http import ResilientClient

# запад, юг, восток, север
CITY_BOUNDS = {
    "Алматы": "76.75,43.15,77.10,43.40",
    "Астана": "71.25,51.00,71.65,51.30",
    "Шымкент": "69.45,42.25,69.75,42.42",
}
# (что искать, тег OpenStreetMap)
KINDS = [
    ("apartment", "tourism:apartment"),
    ("hostel", "tourism:hostel"),
    ("guest house", "tourism:guest_house"),
]
OSM_TYPES = {"N": "node", "W": "way", "R": "relation"}


class OpenStreetMapSource:
    name = "osm"

    def __init__(self, http: ResilientClient, url: str):
        self.http, self.url = http, url

    async def fetch_listings(self, city: str | None = None) -> list[SupplierListing]:
        city = city or "Алматы"
        if city not in CITY_BOUNDS:
            raise Unprocessable(f"Доступные города: {', '.join(CITY_BOUNDS)}")

        found: dict[str, SupplierListing] = {}  # по id, чтобы один объект не попал дважды
        for text, tag in KINDS:
            params = {"q": text, "osm_tag": tag, "bbox": CITY_BOUNDS[city], "limit": 30}
            response = await self.http.request("GET", self.url, params=params)
            try:
                features = response.json()["features"]
            except (ValueError, KeyError) as exc:  # вместо JSON пришла страница с ошибкой
                raise UpstreamError("OpenStreetMap вернул непонятный ответ") from exc
            for feature in features:
                props = feature["properties"]
                if props.get("name"):  # безымянные объекты бронировать нечего
                    listing = self._to_listing(props, city)
                    found[listing.external_id] = listing
        return list(found.values())

    @staticmethod
    def _to_listing(props: dict, city: str) -> SupplierListing:
        street = " ".join(filter(None, [props.get("street"), props.get("housenumber")]))
        return SupplierListing(
            external_id=f"{OSM_TYPES[props['osm_type']]}/{props['osm_id']}",
            title=props["name"][:200],
            description="Данные © участники OpenStreetMap (ODbL). Цена демонстрационная",
            city=city,
            address=street[:200] or "адрес не указан",
            rooms=1,
            max_guests=2,
            price_per_night=20_000,
        )
