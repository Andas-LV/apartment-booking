"""AWS: S3, SQS, SES, Secrets Manager. Хранилище файлов можно переключить на Cloudflare R2.

R2 говорит на том же S3 API, поэтому меняются только endpoint и ключи.
boto3 синхронный, поэтому вызовы уводим в поток через asyncio.to_thread.
"""

import asyncio
import json

import boto3
from botocore.config import Config

from app.core.config import Settings


def s3_client(settings: Settings):
    session = boto3.session.Session()
    if settings.storage_provider == "r2":
        return session.client(
            "s3",
            endpoint_url=settings.r2_endpoint,
            region_name="us-east-1",  # R2 принимает его как синоним "auto"
            config=Config(signature_version="s3v4"),  # старую SigV2 в ссылках R2 отклоняет
            aws_access_key_id=settings.r2_access_key_id or None,
            aws_secret_access_key=settings.r2_secret_access_key or None,
        )
    return session.client("s3", region_name=settings.aws_region)


class AwsServices:
    def __init__(self, settings: Settings):
        self.settings = settings
        session = boto3.session.Session(region_name=settings.aws_region)
        self.s3 = s3_client(settings)
        self.sqs = session.client("sqs")
        self.ses = session.client("ses")
        self.secrets = session.client("secretsmanager")
        self.queue_url = ""

    async def bootstrap(self) -> None:
        """Создаём ресурсы в mock-режиме. В настоящем облаке это делает Terraform."""
        await asyncio.to_thread(self._bootstrap)

    def _bootstrap(self) -> None:
        s = self.settings
        if not s.r2_is_real:  # настоящий бакет уже существует, его не создаём
            extra = {}
            if s.storage_provider == "aws":
                extra["CreateBucketConfiguration"] = {"LocationConstraint": s.aws_region}
            self.s3.create_bucket(Bucket=s.s3_bucket, **extra)
        self.queue_url = self.sqs.create_queue(QueueName=s.sqs_queue)["QueueUrl"]
        self.ses.verify_email_identity(EmailAddress=s.mail_from)

    async def resolve_queue(self) -> None:
        response = await asyncio.to_thread(
            self.sqs.get_queue_url, QueueName=self.settings.sqs_queue
        )
        self.queue_url = response["QueueUrl"]

    async def upload(self, key: str, data: bytes, content_type: str) -> None:
        await asyncio.to_thread(
            self.s3.put_object,
            Bucket=self.settings.s3_bucket,
            Key=self.settings.s3_prefix + key,
            Body=data,
            ContentType=content_type,
        )

    async def download_url(self, key: str, expires: int = 3600) -> str:
        key = self.settings.s3_prefix + key
        if self.settings.cdn_url:  # публичный бакет за Cloudflare CDN
            return f"{self.settings.cdn_url.rstrip('/')}/{key}"
        return await asyncio.to_thread(
            self.s3.generate_presigned_url,
            "get_object",
            Params={"Bucket": self.settings.s3_bucket, "Key": key},
            ExpiresIn=expires,
        )

    async def send_email(self, to: str, subject: str, body: str) -> None:
        await asyncio.to_thread(
            self.ses.send_email,
            Source=self.settings.mail_from,
            Destination={"ToAddresses": [to]},
            Message={"Subject": {"Data": subject}, "Body": {"Text": {"Data": body}}},
        )

    async def enqueue(self, message: dict) -> None:
        await asyncio.to_thread(
            self.sqs.send_message, QueueUrl=self.queue_url, MessageBody=json.dumps(message)
        )

    async def load_secrets(self, secret_id: str) -> dict[str, str]:
        response = await asyncio.to_thread(self.secrets.get_secret_value, SecretId=secret_id)
        return json.loads(response["SecretString"])
