"""MOCK AWS и Cloudflare R2 (moto): boto3 работает как обычно, в интернет ничего не уходит."""

import os

from moto import mock_aws


def start_mock_aws(region: str, r2_endpoint: str | None = None):
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"  # фейковые, чтобы не взять настоящие из ~/.aws
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"
    os.environ["AWS_DEFAULT_REGION"] = region
    if r2_endpoint:  # иначе moto не перехватит чужой S3-совместимый адрес
        os.environ["MOTO_S3_CUSTOM_ENDPOINTS"] = r2_endpoint
    mock = mock_aws()
    mock.start()
    return mock
