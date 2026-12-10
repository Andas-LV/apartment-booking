# multi-stage: в финальном образе нет инструментов сборки
FROM python:3.12-slim AS build
WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
# без extra "local": встроенный PostgreSQL в образ не попадает
RUN pip install --no-cache-dir --prefix=/install . gunicorn uvicorn-worker

FROM python:3.12-slim
WORKDIR /app
COPY --from=build /install /usr/local
ENV PYTHONPATH=/app
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
CMD ["gunicorn", "app.main:app", "-k", "uvicorn_worker.UvicornWorker", "-w", "4", "-b", "0.0.0.0:8000"]
