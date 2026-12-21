import io
import json
import logging

from conftest import PNG_1x1

from shelter import events, logs, storage, worker
from shelter.config import Config


def _upload(client, **fields):
    data = {"name": "Тучка", "species": "cat", "age_months": "14", "story": "Спит <на> батарее",
            **fields}
    data["photo"] = (io.BytesIO(PNG_1x1), "tuchka.png", "image/png")
    return client.post("/animals", data=data, content_type="multipart/form-data")


def test_liveness(client):
    r = client.get("/healthcheck/live")
    assert r.status_code == 200
    assert r.json["status"] == "alive"


def test_readiness_all_dependencies_ok(client):
    r = client.get("/healthcheck/ready")
    assert r.status_code == 200, r.json
    assert all(c["ok"] for c in r.json["checks"].values())


def test_readiness_reports_broken_dependency(client, monkeypatch):
    def boom():
        raise ConnectionError("redis down")
    monkeypatch.setattr(events.r, "ping", boom)
    r = client.get("/healthcheck/ready")
    assert r.status_code == 503
    assert r.json["checks"]["redis"]["ok"] is False


def test_upload_stores_photo_row_and_event(client):
    before = events.r.xlen(Config.STREAM)
    r = _upload(client)
    assert r.status_code == 201, r.json
    body = r.json
    assert storage.get_bytes(body["photo_key"]) == PNG_1x1
    assert events.r.xlen(Config.STREAM) == before + 1

    detail = client.get(f"/animals/{body['id']}").json
    assert detail["name"] == "Тучка"
    assert detail["photo_url"].startswith("http://localhost:8084/shelter-test/")
    assert r.headers["X-Node"] == "pytest"
    assert r.headers["X-Request-ID"]


def test_validation(client):
    assert _upload(client, species="fish").status_code == 400
    bad = client.post("/animals", data={"name": "X", "species": "dog",
                                        "photo": (io.BytesIO(b"hi"), "x.txt", "text/plain")},
                      content_type="multipart/form-data")
    assert bad.status_code == 415
    assert client.get("/animals/999999").status_code == 404


def test_worker_builds_card(client):
    animal_id = _upload(client).json["id"]
    assert client.get(f"/animals/{animal_id}/card").status_code == 404   # ещё не готова

    worker.handle("1-0", {"type": "animal.added", "animal_id": str(animal_id)})

    card = client.get(f"/animals/{animal_id}/card")
    assert card.status_code == 200
    html = card.get_data(as_text=True)
    assert "Тучка ищет дом" in html
    assert "&lt;на&gt;" in html                     # пользовательский текст экранирован
    assert client.get(f"/animals/{animal_id}").json["status"] == "published"


def test_logs_are_json_and_redacted(capsys):
    logs.setup()
    logging.getLogger("test").warning("connect failed with %s", Config.S3_SECRET)
    line = capsys.readouterr().out.strip().splitlines()[-1]
    record = json.loads(line)
    assert record["level"] == "warning"
    assert Config.S3_SECRET not in line and "***" in record["event"]
