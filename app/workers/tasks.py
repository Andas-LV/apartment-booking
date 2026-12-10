import csv
import io

from app.core.config import Settings, get_settings
from app.integrations.aws.clients import s3_client
from app.workers.celery_app import celery


@celery.task(autoretry_for=(ConnectionError,), retry_backoff=True, max_retries=5)
def build_bookings_report(rows: list[dict], key: str, bucket: str, provider: str) -> int:
    """CSV по броням в S3 / R2. Аргументы задачи всегда простые JSON-типы."""
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=["id", "apartment_id", "check_in", "total", "status"]
    )
    writer.writeheader()
    writer.writerows(rows)
    settings: Settings = get_settings().model_copy(update={"storage_provider": provider})
    s3_client(settings).put_object(
        Bucket=bucket,
        Key=settings.s3_prefix + key,
        Body=buffer.getvalue().encode("utf-8-sig"),
        ContentType="text/csv",
    )
    return len(rows)
