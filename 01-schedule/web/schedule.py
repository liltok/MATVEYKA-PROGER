"""Расписание приюта для животных: прогулки, кормления и дежурства волонтёров.

Лабораторная 1. Настройки читаются только из переменных окружения.
"""
import os
from datetime import datetime, timedelta

from flask import Flask, abort, jsonify, request

SHELTER = os.getenv("SHELTER_NAME", "Приют")
OPEN_AT = os.getenv("OPEN_AT", "09:00")                 # начало рабочего дня
WALK_MIN = int(os.getenv("WALK_MINUTES", "30"))         # длительность одной прогулки
DOGS_PER_VOLUNTEER = int(os.getenv("DOGS_PER_VOLUNTEER", "2"))
STAFF_CODE = os.getenv("STAFF_CODE")                    # секрет для служебных данных

DOGS = ["Бублик", "Рекс", "Ласка", "Граф", "Пуля", "Тучка", "Марс"]
CATS = ["Мурка", "Барсик", "Сёма", "Ириска"]

app = Flask(__name__)
app.json.ensure_ascii = False


def walk_plan(volunteers: int):
    """Разбивает собак на прогулочные слоты с учётом лимита собак на волонтёра."""
    per_slot = max(1, volunteers * DOGS_PER_VOLUNTEER)
    start = datetime.strptime(OPEN_AT, "%H:%M")
    slots = []
    for i in range(0, len(DOGS), per_slot):
        t = start + timedelta(minutes=WALK_MIN * (i // per_slot))
        slots.append({"time": t.strftime("%H:%M"), "dogs": DOGS[i:i + per_slot]})
    return slots


@app.route("/status")
def status():
    return jsonify(shelter=SHELTER, ok=True)


@app.route("/animals")
def animals():
    return jsonify(dogs=DOGS, cats=CATS)


@app.route("/plan")
def plan():
    volunteers = request.args.get("volunteers", default=1, type=int)
    if volunteers < 1:
        abort(400, "volunteers должно быть >= 1")
    slots = walk_plan(volunteers)
    return jsonify(
        shelter=SHELTER,
        volunteers=volunteers,
        walk_minutes=WALK_MIN,
        walks=slots,
        feeding=["08:30", "19:00"],
        finish_walks_at=(datetime.strptime(slots[-1]["time"], "%H:%M")
                         + timedelta(minutes=WALK_MIN)).strftime("%H:%M"),
    )


@app.route("/staff/contacts")
def staff():
    if not STAFF_CODE or request.args.get("code") != STAFF_CODE:
        abort(403)
    return jsonify(vet="ветеринар на связи с 10 до 18", duty_phone="внутренний 104")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("WEB_PORT", "5000")))
