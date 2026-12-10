"""Middleware: request_id и метрики Prometheus."""

import time
import uuid

from fastapi import FastAPI, Request
from prometheus_client import Counter, Histogram

from app.core.logging import request_id_var

REQUESTS = Counter("http_requests_total", "HTTP запросы", ["method", "path", "status"])
LATENCY = Histogram("http_request_seconds", "Время ответа", ["method", "path"])


def add_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def observe(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_var.set(rid)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")  # шаблон, а не URL: мало значений метки
        REQUESTS.labels(request.method, path, response.status_code).inc()
        LATENCY.labels(request.method, path).observe(time.perf_counter() - started)
        response.headers["X-Request-ID"] = rid
        return response
