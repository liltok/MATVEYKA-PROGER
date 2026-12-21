"""HTTP API приюта (Flask, фабрика приложения + blueprint)."""
import time
import uuid

from flask import Blueprint, Flask, Response, abort, jsonify, request
from sqlalchemy import insert, select

from . import events, storage
from .config import Config
from .db import animals, create_schema, engine

bp = Blueprint("shelter", __name__)
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
SPECIES = {"dog", "cat", "other"}


def _as_dict(row):
    d = dict(row._mapping)
    d["arrived_at"] = d["arrived_at"].isoformat() if d.get("arrived_at") else None
    return d


@bp.get("/node")
def node():
    return jsonify(node=Config.NODE)


@bp.get("/animals")
def list_animals():
    q = select(animals).order_by(animals.c.id.desc())
    if request.args.get("species"):
        q = q.where(animals.c.species == request.args["species"])
    with engine.connect() as c:
        rows = [_as_dict(r) for r in c.execute(q)]
    return jsonify(node=Config.NODE, count=len(rows), animals=rows)


@bp.get("/animals/<int:animal_id>")
def get_animal(animal_id):
    with engine.connect() as c:
        row = c.execute(select(animals).where(animals.c.id == animal_id)).first()
    if row is None:
        abort(404, "нет такого животного")
    data = _as_dict(row)
    data["photo_url"] = storage.public_link(row.photo_key)
    return jsonify(data)


@bp.get("/animals/<int:animal_id>/card")
def get_card(animal_id):
    with engine.connect() as c:
        key = c.execute(select(animals.c.card_key).where(animals.c.id == animal_id)).scalar()
    if not key:
        abort(404, "карточка ещё не готова")
    return Response(storage.get_bytes(key), mimetype="text/html")


@bp.post("/animals")
def add_animal():
    name = (request.form.get("name") or "").strip()
    species = request.form.get("species", "other")
    photo = request.files.get("photo")
    if not name or species not in SPECIES:
        abort(400, "нужны name и species (dog/cat/other)")
    if photo is None or photo.mimetype not in PHOTO_TYPES:
        abort(415, "нужно фото jpeg/png/webp в поле photo")

    key = f"photos/{time.strftime('%Y/%m')}/{uuid.uuid4().hex}.{PHOTO_TYPES[photo.mimetype]}"
    storage.put(key, photo.stream.read(), photo.mimetype)

    with engine.begin() as c:
        animal_id = c.execute(
            insert(animals).values(
                name=name, species=species,
                age_months=request.form.get("age_months", type=int),
                story=request.form.get("story", ""), photo_key=key,
            ).returning(animals.c.id)
        ).scalar_one()

    event_id = events.emit("animal.added", animal_id=animal_id)
    return jsonify(id=animal_id, photo_key=key, event_id=event_id, node=Config.NODE), 201


def create_app():
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_UPLOAD_MB * 1024 * 1024

    # БД и S3 могли ещё не подняться — несколько попыток при старте
    for attempt in range(30):
        try:
            create_schema()
            storage.ensure_bucket()
            events.ensure_group()
            break
        except Exception as e:  # noqa: BLE001
            print(f"[{Config.NODE}] зависимости не готовы ({attempt}): {e}", flush=True)
            time.sleep(1)

    app.register_blueprint(bp)

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(413)
    @app.errorhandler(415)
    def _err(e):
        return jsonify(error=e.description, code=e.code), e.code

    return app
