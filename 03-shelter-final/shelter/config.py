import os
import socket


class Config:
    NODE = os.getenv("NODE_NAME") or socket.gethostname()

    DATABASE_URL = os.getenv(
        "DATABASE_URL", "postgresql+psycopg2://shelter:shelter@postgres:5432/shelter"
    )

    S3_URL = os.getenv("S3_URL", "http://minio:9000")
    # адрес, по которому браузер сможет открыть подписанную ссылку на фото
    S3_PUBLIC_URL = os.getenv("S3_PUBLIC_URL", "http://localhost:9000")
    S3_KEY = os.getenv("S3_KEY", "")
    S3_SECRET = os.getenv("S3_SECRET", "")
    S3_BUCKET = os.getenv("S3_BUCKET", "shelter-media")

    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
    STREAM = os.getenv("EVENTS_STREAM", "shelter:events")
    GROUP = os.getenv("EVENTS_GROUP", "card-makers")

    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "8"))
