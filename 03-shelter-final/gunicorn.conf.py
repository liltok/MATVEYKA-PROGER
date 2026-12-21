"""Настройки gunicorn. Логи самого gunicorn тоже уходят в JSON (тот же форматтер structlog)."""
import os

from shelter import logs

bind = "0.0.0.0:8000"
workers = int(os.getenv("WEB_WORKERS", "2"))
timeout = 30
graceful_timeout = 20
worker_tmp_dir = "/dev/shm"          # корневая ФС смонтирована только на чтение
accesslog = None                     # access-лог пишет само приложение (с request_id)

logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "shelter.logs.json_formatter"}},
    "handlers": {"stdout": {"class": "logging.StreamHandler", "formatter": "json",
                            "stream": "ext://sys.stdout"}},
    # gunicorn подмешивает свои настройки по умолчанию, где root ссылается на handler
    # "console" — поэтому root задаём явно
    "root": {"handlers": ["stdout"], "level": "INFO"},
    "loggers": {
        "gunicorn.error": {"handlers": ["stdout"], "level": "INFO", "propagate": False},
        "gunicorn.access": {"handlers": [], "level": "WARNING", "propagate": False},
    },
}


def on_starting(server):
    logs.setup()


def post_fork(server, worker):
    logs.setup()
