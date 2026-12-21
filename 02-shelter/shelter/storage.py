"""Работа с объектным хранилищем MinIO по S3 API."""
import boto3
from botocore.client import Config as BotoConfig
from botocore.exceptions import ClientError

from .config import Config

_cfg = BotoConfig(signature_version="s3v4", s3={"addressing_style": "path"})


def _client(endpoint):
    return boto3.client("s3", endpoint_url=endpoint, aws_access_key_id=Config.S3_KEY,
                        aws_secret_access_key=Config.S3_SECRET, region_name="us-east-1",
                        config=_cfg)


s3 = _client(Config.S3_URL)
# Отдельный клиент только для подписи ссылок: подпись включает хост,
# поэтому ссылка должна строиться сразу на внешний адрес MinIO.
_signer = _client(Config.S3_PUBLIC_URL)


def ensure_bucket():
    try:
        s3.head_bucket(Bucket=Config.S3_BUCKET)
    except ClientError:
        try:
            s3.create_bucket(Bucket=Config.S3_BUCKET)
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                raise


def put(key, body, content_type):
    s3.put_object(Bucket=Config.S3_BUCKET, Key=key, Body=body, ContentType=content_type)


def get_bytes(key):
    return s3.get_object(Bucket=Config.S3_BUCKET, Key=key)["Body"].read()


def public_link(key, ttl=900):
    return _signer.generate_presigned_url(
        "get_object", Params={"Bucket": Config.S3_BUCKET, "Key": key}, ExpiresIn=ttl
    )
