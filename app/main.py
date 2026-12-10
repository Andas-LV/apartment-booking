"""Точка входа: uvicorn app.main:app"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1 import health
from app.api.v1.router import build_api_router
from app.container import Container
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import setup_logging
from app.core.middleware import add_middleware
from app.core.observability import setup_observability
from app.seed import seed
from app.workers.runner import start_workers


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # onModuleInit + onModuleDestroy
        container = Container(settings)
        await container.start()
        app.state.container = container
        tasks = []
        if settings.is_mock:
            await seed(container)
            if settings.run_workers:
                tasks = start_workers(container)
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await container.stop()

    app = FastAPI(title="Apartment Booking", version="0.1.0", lifespan=lifespan)
    add_middleware(app)
    setup_observability(app, settings)

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError):
        return JSONResponse({"error": exc.code, "message": exc.message}, status_code=exc.status)

    app.include_router(health.router)
    app.include_router(build_api_router(settings))
    return app


app = create_app()
