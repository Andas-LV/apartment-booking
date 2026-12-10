"""Все внешние зависимости собираются здесь: mock или настоящие. Аналог модуля с providers."""

from typing import Any

import httpx

from app.core.config import Settings
from app.db.embedded import start_embedded_postgres
from app.db.migrate import upgrade_to_head
from app.db.session import Database
from app.integrations.aws.clients import AwsServices
from app.integrations.broker import topics
from app.integrations.cloudflare.turnstile import Turnstile
from app.integrations.payments.gateway import PaymentGateway
from app.integrations.redis.cache import Cache
from app.integrations.redis.client import build_redis
from app.integrations.redis.idempotency import IdempotencyStore
from app.integrations.supplier.http import ResilientClient
from app.integrations.supplier.openstreetmap import OpenStreetMapSource
from app.integrations.supplier.stayhub import StayHubSupplier


class Container:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.aws_mock = None
        self.supplier_mock = None
        self.broker: Any  # InMemoryBroker, RabbitBroker или KafkaBroker
        supplier_transport: httpx.AsyncBaseTransport | None = None
        payment_transport: httpx.AsyncBaseTransport | None = None
        if settings.is_mock:
            from app.mocks.aws import start_mock_aws
            from app.mocks.broker import InMemoryBroker
            from app.mocks.payment_api import create_payment_mock
            from app.mocks.supplier_api import create_supplier_mock
            from app.mocks.turnstile import turnstile_mock_transport

            # с настоящими ключами R2 запросы идут в Cloudflare, без них их перехватывает moto
            mocked_r2 = settings.storage_provider == "r2" and not settings.r2_is_real
            r2 = settings.r2_endpoint if mocked_r2 else None
            self.aws_mock = start_mock_aws(settings.aws_region, r2)
            turnstile_transport = turnstile_mock_transport()
            self.supplier_mock = create_supplier_mock()
            supplier_transport = httpx.ASGITransport(app=self.supplier_mock)
            payment_transport = httpx.ASGITransport(app=create_payment_mock())
        else:
            turnstile_transport = None

        if settings.broker == "rabbitmq":
            from app.integrations.broker.rabbitmq import RabbitBroker

            self.broker = RabbitBroker(settings.rabbitmq_url)
        elif settings.broker == "kafka":
            from app.integrations.broker.kafka import KafkaBroker

            self.broker = KafkaBroker(settings.kafka_bootstrap)
        else:
            from app.mocks.broker import InMemoryBroker

            self.broker = InMemoryBroker()

        def http(base_url: str, transport) -> ResilientClient:
            client = httpx.AsyncClient(base_url=base_url, transport=transport, timeout=5.0)
            return ResilientClient(client)

        self.db: Database  # создаётся в start(): адрес встроенного Postgres заранее неизвестен
        self._turnstile_http = httpx.AsyncClient(transport=turnstile_transport, timeout=5.0)
        self.turnstile = Turnstile(self._turnstile_http, settings.turnstile_secret)
        self.redis = build_redis(settings)
        self.cache = Cache(self.redis)
        self.idempotency = IdempotencyStore(self.redis)
        self.aws = AwsServices(settings)
        self._supplier_http = http(settings.supplier_url, supplier_transport)
        self._payment_http = http(settings.payment_url, payment_transport)
        self._public_http = ResilientClient(
            httpx.AsyncClient(timeout=30.0, headers={"User-Agent": "apartment-booking-demo/0.1"}),
            attempts=2,
        )
        self.supplier = StayHubSupplier(self._supplier_http)
        self.osm = OpenStreetMapSource(self._public_http, settings.photon_url)
        self.payments = PaymentGateway(self._payment_http)

    async def start(self) -> None:
        url = self.settings.database_url
        if self.settings.is_mock:
            url = url or await start_embedded_postgres(self.settings.pg_data_dir)
            await upgrade_to_head(url)  # в проде миграции запускает отдельный шаг деплоя
            await self.aws.bootstrap()
        else:
            if not url:
                raise RuntimeError("В real-режиме нужен DATABASE_URL")
            await self.aws.resolve_queue()
        self.db = Database(url)
        from app.workers.consumers import register_consumers

        register_consumers(self, topics)
        await self.broker.start()

    async def stop(self) -> None:
        await self.broker.stop()
        for client in (self._supplier_http, self._payment_http, self._public_http):
            await client.close()
        await self._turnstile_http.aclose()
        await self.redis.aclose()
        await self.db.dispose()
        if self.aws_mock:
            self.aws_mock.stop()
