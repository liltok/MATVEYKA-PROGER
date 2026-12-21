"""Тесты запускаются без Docker: SQLite вместо PostgreSQL, moto вместо MinIO,
fakeredis вместо Redis. Переменные окружения задаём ДО импорта приложения."""
import os
import sys
import tempfile
from pathlib import Path

import fakeredis
import pytest
from moto import mock_aws

_db_file = Path(tempfile.mkdtemp()) / "test.db"
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_db_file}",
    "S3_URL": "https://s3.us-east-1.amazonaws.com",   # этот адрес moto перехватывает
    "S3_PUBLIC_URL": "http://localhost:8084",
    "S3_KEY": "test-key",
    "S3_SECRET": "super-secret-value",
    "S3_BUCKET": "shelter-test",
    "NODE_NAME": "pytest",
    "AWS_DEFAULT_REGION": "us-east-1",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_aws = mock_aws()
_aws.start()      # boto3-клиенты создаются при импорте модуля storage

from shelter import events, web  # noqa: E402


@pytest.fixture(scope="session")
def app():
    events.r = fakeredis.FakeRedis(decode_responses=True)
    application = web.create_app()
    application.config["TESTING"] = True
    yield application
    _aws.stop()


@pytest.fixture()
def client(app):
    return app.test_client()


# минимальный валидный PNG 1x1
PNG_1x1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
