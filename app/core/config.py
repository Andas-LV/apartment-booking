"""Настройки из переменных окружения. Аналог @nestjs/config + валидация."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_mode: Literal["mock", "real"] = "mock"
    database_url: str = ""  # пусто = встроенный PostgreSQL (только в mock-режиме)
    pg_data_dir: str = "var/pgdata"
    # пусто / memory = замена в памяти процесса, иначе настоящий сервис
    redis_url: str = ""
    broker: Literal["memory", "kafka", "rabbitmq"] = "memory"
    kafka_bootstrap: str = "localhost:9092"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"
    aws_region: str = "eu-central-1"
    storage_provider: Literal["aws", "r2"] = "aws"  # r2 = Cloudflare R2
    s3_bucket: str = "apartments-media"
    r2_account_id: str = "demo-account"
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    s3_prefix: str = ""  # папка внутри бакета, чтобы не мешать чужим файлам
    cdn_url: str = ""
    sqs_queue: str = "notifications"
    mail_from: str = "noreply@example.com"
    supplier_url: str = "http://supplier.mock"
    payment_url: str = "http://payments.mock"
    # настоящий открытый поиск по OpenStreetMap
    photon_url: str = "https://photon.komoot.io/api/"

    jwt_secret: str = "dev-only-secret-change-me-32-characters!"
    access_ttl_sec: int = 15 * 60
    refresh_ttl_sec: int = 14 * 24 * 3600
    webhook_secret: str = "dev-webhook-secret"

    turnstile_secret: str = "mock-turnstile-secret"
    turnstile_required: bool = False  # требовать капчу при регистрации
    trust_cloudflare: bool = False  # брать IP из CF-Connecting-IP (только за Cloudflare!)

    sentry_dsn: str = ""
    sentry_environment: str = "local"
    otel_endpoint: str = ""
    log_json: bool = False

    booking_ttl_sec: int = 15 * 60  # сколько ждём оплату
    rate_limit_per_minute: int = 60
    run_workers: bool = True  # в mock-режиме воркеры живут внутри API-процесса

    @property
    def r2_endpoint(self) -> str:
        return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"

    @property
    def r2_is_real(self) -> bool:
        return self.storage_provider == "r2" and bool(self.r2_access_key_id)

    @property
    def celery_enabled(self) -> bool:
        """Отдельный воркер имеет смысл, только если файл увидят оба процесса (настоящий R2)."""
        return self.broker == "rabbitmq" and self.r2_is_real

    @property
    def is_mock(self) -> bool:
        return self.app_mode == "mock"


@lru_cache  # singleton, как провайдер в Nest
def get_settings() -> Settings:
    return Settings()
