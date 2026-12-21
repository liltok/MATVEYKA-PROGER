"""Воркер карточек «Ищу дом» (Redis Streams, consumer group) — итоговая версия."""
import html
import signal
import socket

import structlog
from sqlalchemy import select, update

from . import events, logs, storage
from .config import Config
from .db import animals, engine

log = logs.get("shelter.worker")
CONSUMER = socket.gethostname()
SPECIES_RU = {"dog": "Собака", "cat": "Кошка", "other": "Питомец"}
_stop = False

CARD = """<!doctype html><html lang="ru"><meta charset="utf-8">
<title>{name} ищет дом</title>
<body style="font-family:sans-serif;max-width:480px;margin:2em auto">
<h1>{name} ищет дом</h1>
<p><b>{species}</b>, возраст: {age}</p>
<p>{story}</p>
<img src="{photo}" alt="{name}" style="max-width:100%">
<p style="color:#777">Ссылка на фото действует 7 дней.</p>
</body></html>"""


def build_card(animal_id: int) -> str:
    with engine.connect() as c:
        a = c.execute(select(animals).where(animals.c.id == animal_id)).first()
    if a is None:
        raise LookupError(f"animal {animal_id} not found")
    age = f"{a.age_months // 12} г. {a.age_months % 12} мес." if a.age_months else "не указан"
    page = CARD.format(
        name=html.escape(a.name), species=SPECIES_RU.get(a.species, "Питомец"), age=age,
        story=html.escape(a.story or ""), photo=storage.public_link(a.photo_key, ttl=7 * 86400),
    )
    key = f"cards/{animal_id}.html"
    storage.put(key, page.encode(), "text/html; charset=utf-8")
    with engine.begin() as c:
        c.execute(update(animals).where(animals.c.id == animal_id)
                  .values(card_key=key, status="published"))
    return key


def handle(msg_id, fields):
    structlog.contextvars.bind_contextvars(event_id=msg_id, request_id=fields.get("request_id"))
    if fields.get("type") == "animal.added":
        key = build_card(int(fields["animal_id"]))
        log.info("card_published", animal_id=int(fields["animal_id"]), card_key=key)


def _graceful(signum, _frame):
    global _stop
    _stop = True
    log.info("stop_requested", signal=signum)


def run(block_ms=2000):
    logs.setup()
    signal.signal(signal.SIGTERM, _graceful)
    signal.signal(signal.SIGINT, _graceful)
    events.ensure_group()
    log.info("worker_started", stream=Config.STREAM, group=Config.GROUP, consumer=CONSUMER)

    cursor = "0"            # сначала неподтверждённые сообщения прошлого запуска
    while not _stop:
        try:
            resp = events.r.xreadgroup(Config.GROUP, CONSUMER, {Config.STREAM: cursor},
                                       count=10, block=block_ms)
        except Exception as e:  # noqa: BLE001
            log.error("redis_unavailable", error=str(e))
            continue
        messages = resp[0][1] if resp else []
        if cursor == "0":
            cursor = ">"
        for msg_id, fields in messages:
            try:
                handle(msg_id, fields)
                events.r.xack(Config.STREAM, Config.GROUP, msg_id)
            except Exception as e:  # noqa: BLE001
                log.error("card_failed", error=str(e))   # без XACK -> останется в PEL
            finally:
                structlog.contextvars.clear_contextvars()
    log.info("worker_stopped")


if __name__ == "__main__":
    run()
