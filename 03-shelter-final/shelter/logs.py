"""Структурированные логи на structlog.

* каждая строка — один JSON-объект в stdout (ошибки — в stderr);
* stdlib-логи (gunicorn, botocore и т.д.) проходят через тот же рендерер;
* процессор redact_secrets вычищает значения паролей из любого поля.
"""
import logging
import os
import sys

import structlog

from .config import Config

_SECRETS = [s for s in (Config.S3_SECRET, os.getenv("PG_PASSWORD"), os.getenv("REDIS_PASSWORD"))
            if s and len(s) >= 4]
# пароль может оказаться внутри DSN: postgresql://user:PASS@host
_dsn_password = Config.DATABASE_URL.split("@")[0].rsplit(":", 1)[-1] if "@" in Config.DATABASE_URL else ""
if len(_dsn_password) >= 4:
    _SECRETS.append(_dsn_password)


def redact_secrets(_logger, _method, event_dict):
    for k, v in event_dict.items():
        if isinstance(v, str):
            for s in _SECRETS:
                if s in v:
                    v = v.replace(s, "***")
            event_dict[k] = v
    return event_dict


def add_node(_logger, _method, event_dict):
    event_dict.setdefault("node", Config.NODE)
    return event_dict


SHARED = [
    structlog.contextvars.merge_contextvars,      # request_id из middleware
    structlog.stdlib.add_log_level,
    structlog.stdlib.add_logger_name,
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    add_node,
]


class _BelowError(logging.Filter):
    def filter(self, record):
        return record.levelno < logging.ERROR


def json_formatter():
    """Форматтер для stdlib logging; используется и в gunicorn.conf.py."""
    return structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=SHARED,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,
            redact_secrets,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
    )


def setup(level="INFO"):
    structlog.configure(
        processors=[*SHARED, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    formatter = json_formatter()
    out = logging.StreamHandler(sys.stdout)
    out.addFilter(_BelowError())
    err = logging.StreamHandler(sys.stderr)
    err.setLevel(logging.ERROR)
    for h in (out, err):
        h.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers[:] = [out, err]
    root.setLevel(level)
    for noisy in ("botocore", "boto3", "urllib3", "s3transfer"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get(name):
    return structlog.get_logger(name)
