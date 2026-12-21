"""HTTP API приюта — итоговая версия: логи, проверки состояния, request_id."""
import time
import uuid

import structlog
from flask import Blueprint, Flask, Response, abort, g, jsonify, request
from sqlalchemy import insert, select, text

from . import events, logs, storage
from .config import Config
from .db import animals, create_schema, engine

log = logs.get("shelter.web")
bp = Blueprint("shelter", __name__)
health = Blueprint("health", __name__, url_prefix="/healthcheck")

PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
SPECIES = {"dog", "cat", "other"}


def _as_dict(row):
    d = dict(row._mapping)
    d["arrived_at"] = d["arrived_at"].isoformat() if d.get("arrived_at") else None
    return d


# ---------------------------------------------------------------- health
@health.get("/live")
def live():
    """Liveness: процесс отвечает. Зависимости не проверяем — при падении БД
    перезапуск веб-реплик ничего бы не исправил."""
    return jsonify(status="alive", node=Config.NODE)


@health.get("/ready")
def ready():
    """Readiness: PostgreSQL, MinIO и Redis доступны — можно принимать трафик."""
    def db_probe():
        with engine.connect() as c:
            c.execute(text("SELECT 1"))

    checks = {}
    probes = {
        "postgres": db_probe,
        "minio": lambda: storage.s3.head_bucket(Bucket=Config.S3_BUCKET),
        "redis": lambda: events.r.ping(),
    }
    for name, probe in probes.items():
        started = time.perf_counter()
        try:
            probe()
            checks[name] = {"ok": True, "ms": round((time.perf_counter() - started) * 1000, 1)}
        except Exception as e:  # noqa: BLE001
            checks[name] = {"ok": False}
            log.error("dependency_unavailable", dependency=name, error=f"{type(e).__name__}: {e}")
    ok = all(c["ok"] for c in checks.values())
    return jsonify(status="ready" if ok else "not_ready", node=Config.NODE, checks=checks), (200 if ok else 503)


# ---------------------------------------------------------------- API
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

    event_id = events.emit("animal.added", animal_id=animal_id, request_id=g.request_id)
    log.info("animal_added", animal_id=animal_id, photo_key=key, event_id=event_id)
    return jsonify(id=animal_id, photo_key=key, event_id=event_id, node=Config.NODE), 201


# ---------------------------------------------------------------- app
def wait_for_dependencies(attempts=30):
    for attempt in range(1, attempts + 1):
        try:
            create_schema()
            storage.ensure_bucket()
            events.ensure_group()
            log.info("dependencies_ready")
            return
        except Exception as e:  # noqa: BLE001
            log.warning("dependencies_not_ready", attempt=attempt, error=str(e))
            time.sleep(1)
    raise RuntimeError("dependencies unavailable")


def create_app(wait=True):
    logs.setup()
    app = Flask(__name__)
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_UPLOAD_MB * 1024 * 1024
    if wait:
        wait_for_dependencies()

    @app.before_request
    def _bind_request():
        g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        g.t0 = time.perf_counter()
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=g.request_id)

    @app.after_request
    def _access_log(resp):
        resp.headers["X-Request-ID"] = g.request_id
        resp.headers["X-Node"] = Config.NODE
        if not request.path.startswith("/healthcheck") or resp.status_code >= 400:
            log.info("http", method=request.method, path=request.path, status=resp.status_code,
                     ms=round((time.perf_counter() - g.t0) * 1000, 1))
        return resp

    @app.teardown_request
    def _unbind(_exc):
        structlog.contextvars.clear_contextvars()   # чтобы request_id не «прилипал» к чужим логам

    app.register_blueprint(bp)
    app.register_blueprint(health)

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(413)
    @app.errorhandler(415)
    def _err(e):
        return jsonify(error=e.description, code=e.code), e.code

    return app
