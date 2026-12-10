"""structlog: структурные логи (JSON в проде). contextvar = AsyncLocalStorage из Node."""

import logging
from contextvars import ContextVar
from typing import Any

import structlog
from structlog.typing import EventDict

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def _add_request_id(_logger: Any, _method: str, event: EventDict) -> EventDict:
    event["request_id"] = request_id_var.get()
    return event


def setup_logging(json_logs: bool = False) -> None:
    renderer = (
        structlog.processors.JSONRenderer(ensure_ascii=False)
        if json_logs
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    handler = logging.StreamHandler()
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=[  # обычные logging-записи проходят через те же процессоры
                structlog.stdlib.add_log_level,
                structlog.stdlib.add_logger_name,
                structlog.processors.TimeStamper(fmt="iso"),
                _add_request_id,
                structlog.processors.format_exc_info,
            ],
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
