"""Celery (аналог BullMQ): тяжёлые задачи по запросу, отдельными процессами.

BROKER=memory: task_always_eager, задача выполняется сразу.
BROKER=rabbitmq и настоящий R2: celery -A app.workers.celery_app worker --loglevel=info
"""

from celery import Celery

from app.core.config import get_settings
from app.core.observability import setup_sentry

settings = get_settings()
setup_sentry(settings)
celery = Celery("booking", include=["app.workers.tasks"])
celery.conf.update(
    broker_url=settings.rabbitmq_url if settings.celery_enabled else "memory://",
    task_always_eager=not settings.celery_enabled,
    task_eager_propagates=True,
    task_acks_late=True,  # подтверждать после выполнения, а не при получении
    worker_prefetch_multiplier=1,
    task_serializer="json",
)
