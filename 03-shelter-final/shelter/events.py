"""Очередь задач на Redis Streams.

В отличие от простого списка (LPUSH/BRPOP), поток с группой потребителей
хранит сообщение, пока воркер не подтвердит его (XACK). Если воркер упал
посреди обработки, сообщение остаётся в списке ожидающих (PEL) и будет
подобрано заново.
"""
import redis

from .config import Config

r = redis.Redis.from_url(Config.REDIS_URL, decode_responses=True)


def ensure_group():
    try:
        r.xgroup_create(Config.STREAM, Config.GROUP, id="0", mkstream=True)
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):      # группа уже есть — это нормально
            raise


def emit(event_type, **fields):
    payload = {"type": event_type, **{k: str(v) for k, v in fields.items()}}
    return r.xadd(Config.STREAM, payload, maxlen=10_000, approximate=True)
