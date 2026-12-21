"""Воркер: по событию animal.added собирает HTML-карточку «Ищу дом»
и кладёт её в MinIO (cards/<id>.html)."""
import html
import socket

from sqlalchemy import select, update

from . import events, storage
from .config import Config
from .db import animals, engine

CONSUMER = socket.gethostname()
SPECIES_RU = {"dog": "Собака", "cat": "Кошка", "other": "Питомец"}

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
    if fields.get("type") != "animal.added":
        return
    key = build_card(int(fields["animal_id"]))
    print(f"[worker {CONSUMER}] {msg_id}: карточка {key} готова", flush=True)


def run():
    events.ensure_group()
    print(f"[worker {CONSUMER}] читаю {Config.STREAM} в группе {Config.GROUP}", flush=True)
    # сначала добираем «свои» неподтверждённые сообщения (id=0), потом новые (">")
    cursor = "0"
    while True:
        resp = events.r.xreadgroup(Config.GROUP, CONSUMER, {Config.STREAM: cursor},
                                   count=10, block=5000)
        messages = resp[0][1] if resp else []
        if cursor == "0":
            cursor = ">"            # «хвосты» прошлого запуска просматриваем один раз
        if not messages:
            continue
        for msg_id, fields in messages:
            try:
                handle(msg_id, fields)
                events.r.xack(Config.STREAM, Config.GROUP, msg_id)
            except Exception as e:  # noqa: BLE001
                print(f"[worker {CONSUMER}] {msg_id}: ошибка {e}", flush=True)
                # не подтверждаем: сообщение останется в PEL для повторной обработки


if __name__ == "__main__":
    run()
