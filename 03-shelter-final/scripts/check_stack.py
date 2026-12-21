#!/usr/bin/env python3
"""Сценарий защиты: проверяет поднятый стек по пунктам задания.

    docker compose up -d --build --wait
    python3 scripts/check_stack.py            # всё по порядку
    python3 scripts/check_stack.py balance    # только один пункт

Только стандартная библиотека Python 3.9+ — ставить ничего не нужно.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(line.split("=", 1) for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
           if line and not line.startswith("#") and "=" in line)
BASE = f"http://localhost:{ENV.get('GATEWAY_PORT', '8084')}"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
STATE = {}


def say(ok, text):
    print(("  \033[32m✔\033[0m " if ok else "  \033[31m✘\033[0m ") + text)
    if not ok:
        sys.exit(1)


def http(method, path, body=None, headers=None):
    req = urllib.request.Request(BASE + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def compose(*args):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout


def wait_ready(timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if http("GET", "/healthcheck/ready")[0] == 200:
                return True
        except OSError:
            pass
        time.sleep(2)
    return False


def multipart(fields, file_field, filename, content, ctype):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
                  f'filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n').encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"}


# ------------------------------------------------------------------ шаги
def step_ready():
    print("1. Стек поднят и готов")
    say(wait_ready(), f"{BASE}/healthcheck/ready -> 200 (PostgreSQL, MinIO, Redis доступны)")


def step_nonroot():
    print("2. Контейнеры приложения работают не от root")
    for svc in ("web-1", "web-2", "card-worker"):
        out = compose("exec", "-T", svc, "id").strip()
        say(not out.startswith("uid=0"), f"{svc}: {out}")
    rc = subprocess.run(["docker", "compose", "exec", "-T", "web-1", "touch", "/code/x"],
                        cwd=ROOT, capture_output=True).returncode
    say(rc != 0, "запись в файловую систему контейнера запрещена (read_only)")


def step_upload():
    print("3. Загрузка фото -> MinIO + PostgreSQL + Redis Stream -> воркер")
    body, headers = multipart({"name": "Пуля", "species": "dog", "age_months": "40",
                               "story": "Самая быстрая на прогулке"}, "photo", "pulya.png", PNG, "image/png")
    code, _, raw = http("POST", "/animals", body, headers)
    say(code == 201, f"POST /animals -> {code} {raw.decode()[:120]}")
    STATE["id"] = json.loads(raw)["id"]

    detail = json.loads(http("GET", f"/animals/{STATE['id']}")[2])
    photo_path = detail["photo_url"].split(BASE, 1)[1]
    code, _, data = http("GET", photo_path)
    say(code == 200 and data == PNG, "фото открывается по подписанной ссылке через nginx (объект в MinIO)")

    for _ in range(20):
        code, _, html = http("GET", f"/animals/{STATE['id']}/card")
        if code == 200:
            break
        time.sleep(1)
    say(code == 200 and "ищет дом" in html.decode(), "воркер собрал карточку «Ищу дом» (cards/<id>.html)")


def step_persistence():
    print("4. Данные переживают пересоздание контейнера БД")
    compose("rm", "-sf", "postgres")
    compose("up", "-d", "postgres")
    say(wait_ready(), "postgres пересоздан, стек снова готов")
    code, _, raw = http("GET", f"/animals/{STATE['id']}")
    say(code == 200 and json.loads(raw)["name"] == "Пуля", f"запись id={STATE['id']} на месте")


def step_balance():
    print("5. Балансировка между репликами")
    nodes = [json.loads(http("GET", "/node")[2])["node"] for _ in range(6)]
    print("    ответы:", " ".join(nodes))
    say({"web-1", "web-2"} <= set(nodes), "отвечают обе реплики")


def step_logs():
    print("6. Логи: JSON и без секретов")
    raw = compose("logs", "--no-color", "--no-log-prefix", "web-1", "web-2", "card-worker", "gateway")
    lines = [ln for ln in raw.splitlines() if ln.strip().startswith("{")]
    say(len(lines) > 0 and all(json.loads(ln) for ln in lines), f"{len(lines)} строк в формате JSON")
    secrets = [ENV[k] for k in ("PG_PASSWORD", "MINIO_PASSWORD", "REDIS_PASSWORD")]
    leaked = [ln for ln in raw.splitlines() if any(s in ln for s in secrets)]
    say(not leaked, "пароли из .env в логах не встречаются")


STEPS = {"ready": step_ready, "nonroot": step_nonroot, "upload": step_upload,
         "persistence": step_persistence, "balance": step_balance, "logs": step_logs}

if __name__ == "__main__":
    os.chdir(ROOT)
    chosen = sys.argv[1:] or list(STEPS)
    if "persistence" in chosen and "upload" not in chosen:
        chosen.insert(chosen.index("persistence"), "upload")
    for name in chosen:
        STEPS[name]()
    print("\n\033[32mГотово: все проверки пройдены\033[0m")
