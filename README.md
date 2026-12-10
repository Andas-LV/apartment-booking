# Apartment Booking

![ci](https://github.com/Andas-LV/apartment-booking/actions/workflows/ci.yml/badge.svg)

Учебный backend бронирования квартир: FastAPI, PostgreSQL, SQLAlchemy ORM, Redis,
Kafka или RabbitMQ, Celery, AWS, Cloudflare.

**Ничего устанавливать и поднимать не нужно:** PostgreSQL 16 встроенный (пакет `pgserver`,
данные в `var/pgdata`), остальные внешние системы в режиме `mock` заменены заглушками.

## Запуск с настоящими сервисами (Docker)

```powershell
docker compose up -d --build
```

| Что | Адрес | Вход |
|---|---|---|
| API (Swagger) | http://localhost:8000/docs | admin@example.com / admin12345 |
| то же через nginx | http://localhost:8080 | |
| PostgreSQL | localhost:5433, база `booking` | app / app |
| Redis | localhost:6380 | |
| RabbitMQ | http://localhost:15672 | app / app |
| Prometheus | http://localhost:9090 | |
| Grafana | http://localhost:3001 | admin / admin (спросит новый пароль) |

Порты 5432, 6379 и 3000 на этой машине заняты другими программами, поэтому здесь другие.
Файлы идут в Cloudflare R2, если в `.env` заданы `STORAGE_PROVIDER=r2` и ключи.
Платежи, StayHub, SES и SQS остаются заглушками. Остановить: `docker compose down`
(данные сохраняются; `down -v` удаляет и их).

`.\tasks.ps1 dev` берёт тот же `.env`: контейнеры postgres, redis, rabbitmq должны работать,
а контейнер `api` нужно остановить, он занимает порт 8000.

## Первый запуск после клонирования

```powershell
uv sync --all-extras
```

## Запуск (PowerShell)

```powershell
.\tasks.ps1 dev
```

Swagger: http://127.0.0.1:8000/docs

```powershell
.\tasks.ps1 test
```

Демо-пользователи: `user@example.com` / `user12345`, `admin@example.com` / `admin12345`.

## Что настоящее, а что мок

| Система | В mock-режиме | В real-режиме |
|---|---|---|
| БД | **настоящий** PostgreSQL 16, встроенный | PostgreSQL (RDS) |
| Redis | fakeredis (`app/mocks/redis.py`) | Redis |
| Kafka / RabbitMQ | очередь в памяти (`app/mocks/broker.py`) | aiokafka или aio-pika (`BROKER=`) |
| Celery | задача выполняется сразу (eager) | воркер через RabbitMQ |
| AWS S3, SQS, SES, Secrets Manager | moto (`app/mocks/aws.py`) | boto3 в настоящий AWS |
| Cloudflare R2 (`STORAGE_PROVIDER=r2`) | moto | тот же boto3, другой endpoint |
| Cloudflare Turnstile | `app/mocks/turnstile.py` | HTTP |
| Sentry, OpenTelemetry | выключены (пустые адреса) | включаются адресом |
| Сервис квартир StayHub | `app/mocks/supplier_api.py` | HTTP |
| Платёжка | `app/mocks/payment_api.py` | HTTP |
| OpenStreetMap | **настоящий** открытый API, только по ручному вызову: `POST /api/v1/admin/sync/osm?city=Алматы` | он же |

Docker Compose и CI проверены. `APP_MODE=real`, Kubernetes и Terraform написаны для структуры
и **не запускались**.

## Инструменты

| Задача | Что используется | Аналог из Node |
|---|---|---|
| пакеты и lock-файл | uv, `pyproject.toml`, `uv.lock` | pnpm |
| линт и формат | Ruff | ESLint + Prettier |
| типы | mypy | tsc |
| тесты | pytest | Jest |
| миграции | Alembic | Prisma Migrate |
| фоновые задачи | Celery | BullMQ |
| логи, ошибки, трейсы | structlog, Sentry, OpenTelemetry | pino, Sentry, OTel |
| инфраструктура | Terraform (`deploy/terraform`) | то же |

## Что здесь от PostgreSQL

| Приём | Где |
|---|---|
| `SELECT ... FOR UPDATE` | `repositories/apartments.py`, `bookings.py` |
| `FOR UPDATE SKIP LOCKED` | `repositories/outbox.py` |
| `INSERT ... ON CONFLICT DO UPDATE` | `upsert_external` |
| полнотекстовый поиск (`tsvector` + GIN), параметр `q` | `models/apartment.py` |
| частичные индексы | `outbox`, `bookings` |
| `JSONB` | `models/outbox.py` |

## Структура: где что искать (с переводом на NestJS)

```
app/
├── main.py              main.ts: сборка приложения, lifespan, фильтр ошибок
├── container.py         AppModule: выбирает mock или настоящие зависимости
├── seed.py              демо-данные
├── api/
│   ├── deps.py          providers + guards (Depends)
│   └── v1/              controllers: auth, apartments, bookings, payments, admin, ws, health
├── schemas/             DTO (Pydantic = class-validator)
├── services/            бизнес-логика, границы транзакций
├── repositories/        запросы к БД
├── models/              entities (SQLAlchemy ORM)
├── db/                  подключение и базовые классы
├── integrations/        внешний мир
│   ├── redis/           кэш, лок, rate limit, идемпотентность
│   ├── broker/          контракт брокера, Kafka, топики
│   ├── aws/             S3, SQS, SES
│   ├── supplier/        адаптеры: StayHub, OpenStreetMap, retry + circuit breaker
│   ├── cloudflare/      Turnstile
│   └── payments/        шлюз и проверка подписи
├── workers/             outbox relay, консьюмеры, планировщик, Celery
├── core/                config, errors, security, logging, middleware, observability
└── mocks/               все заглушки в одном месте
migrations/              Alembic
tests/                   unit и integration
deploy/                  terraform (AWS + Cloudflare), nginx, k8s, prometheus, grafana
```

Путь запроса: `api → services → repositories → models`. Слой ниже не знает о слое выше.

## Транзакция бронирования

```mermaid
sequenceDiagram
    participant C as Клиент
    participant A as API
    participant R as Redis
    participant S as StayHub
    participant D as БД
    C->>A: POST /bookings + Idempotency-Key
    A->>R: rate limit, ключ идемпотентности
    A->>R: SET NX lock:apartment:{id}
    A->>D: даты свободны?
    A->>S: резерв (только внешние квартиры)
    A->>D: BEGIN: booking + booking_nights + outbox, COMMIT
    alt ошибка в БД
        A->>S: отмена резерва (Saga)
        A-->>C: 409
    else успех
        A-->>C: 201 pending_payment
    end
```

## Что происходит после

```mermaid
flowchart LR
    O[(outbox)] --> W[relay] --> K[[брокер]]
    K --> N[письмо SES + SQS]
    K --> I[чек в S3]
    K --> WS[WebSocket клиенту]
    K --> ST[статистика в Redis]
    P[платёжка] -- webhook с подписью --> A[API] --> O
    T[планировщик] -- нет оплаты 15 мин --> X[expired, даты свободны]
```

Двойную бронь не пускают три уровня: Redis-лок, проверка дат и
`UNIQUE(apartment_id, night)` в таблице `booking_nights`.

## Основные эндпоинты

| Метод | Путь | Что делает |
|---|---|---|
| POST | `/api/v1/auth/register`, `login`, `refresh`, `logout` | JWT с ротацией refresh |
| GET | `/api/v1/apartments` | список: фильтры, даты, сортировка, страницы, кэш |
| GET | `/api/v1/apartments/{id}`, `/availability`, `/reviews` | карточка, занятые ночи, отзывы |
| POST | `/api/v1/bookings` | бронь (нужен `Idempotency-Key`) |
| GET | `/api/v1/bookings`, `/{id}` | мои брони |
| POST | `/api/v1/bookings/{id}/pay`, `/cancel` | оплата, отмена |
| POST | `/api/v1/payments/webhook` | ответ платёжки |
| GET/POST | `/api/v1/admin/...` | все брони, синхронизация, статистика |
| WS | `/api/v1/ws/bookings` | статусы в реальном времени |
| GET | `/health/live`, `/health/ready`, `/metrics` | эксплуатация |

## С чего читать код

1. `app/api/v1/bookings.py`
2. `app/services/bookings.py`
3. `app/models/booking.py`
4. `app/workers/outbox_relay.py` и `consumers.py`
5. `tests/integration/test_bookings.py`: каждый тест это один сценарий
