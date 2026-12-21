## Лабораторная 3 — приют, итоговый проект

Это проект второй лабораторной, к которому добавлены структурированные логи, проверки состояния, ограничения прав, автотесты, CI/CD и манифесты Kubernetes. **Этот каталог — корень репозитория.**

```
shelter/            приложение: web.py (Flask), worker.py, db.py (SQLAlchemy), storage.py, events.py, logs.py
gunicorn.conf.py    настройки gunicorn, включая JSON-логи самого gunicorn
tests/              pytest без Docker: SQLite + moto (S3) + fakeredis
scripts/check_stack.py   сценарий защиты, нужна только стандартная библиотека Python
k8s/                1-infra.yaml (БД, MinIO, Redis, Secret), 2-app.yaml (веб, HPA, воркер)
.github/workflows/ci.yml
```

### Запуск и защита
```bash
cp .env.example .env
docker compose up -d --build --wait
python3 scripts/check_stack.py          # или по одному шагу: ... check_stack.py balance
```
Скрипт проходит по шагам:
1. **ready** — проверяет `/healthcheck/ready`;
2. **nonroot** — `id` в контейнерах и запрет записи на диск;
3. **upload** — загружает фото, открывает его по подписанной ссылке и проверяет, что воркер собрал карточку;
4. **persistence** — пересоздаёт контейнер postgres и проверяет, что запись на месте;
5. **balance** — отвечают обе реплики;
6. **logs** — все строки в JSON, паролей нет.

### Безопасность и логи
- **Non-root.** Пользователь `keeper` с UID/GID 2000. Код принадлежит root, поэтому процесс приложения не может его изменить.
- **Ограничения в compose** (`app-base.yml`): `read_only`, `tmpfs /tmp`, `cap_drop: ALL`, `no-new-privileges`, `pids_limit`, `mem_limit`. Gunicorn хранит служебные файлы в `/dev/shm`.
- **Открытые порты.** Наружу открыт только `gateway` (nginx) на порту 8084. Подписанные ссылки на фото тоже проходят через nginx (`/shelter-media/`), а сам MinIO, база и Redis наружу не публикуются. Redis дополнительно закрыт паролем.
- **Логи.** Используется `structlog`, каждая строка — JSON. В JSON пишут и приложение, и сам gunicorn (`logconfig_dict`), и nginx (`log_format`).
  - Поля: `timestamp`, `level`, `logger`, `event`, `node`, `request_id`.
  - Nginx создаёт `X-Request-ID`, API передаёт его в событие Redis Stream, а воркер пишет его в свои логи. Так один запрос можно проследить по всем сервисам.
- **Маскировка секретов.** Процессор `redact_secrets` заменяет пароли (включая пароль из DSN) на `***` в любом поле записи.
- **Проверки состояния.** `/healthcheck/live` — liveness: процесс жив. `/healthcheck/ready` — readiness: проверяет PostgreSQL, MinIO и Redis, показывает время ответа каждой зависимости и отвечает 503, если какая-то недоступна.

### CI/CD
| Задача | Что делает |
|---|---|
| `unit-tests` | `pytest` на чистом runner-е без Docker (7 тестов) |
| `image` | `docker compose config`, сборка через Buildx с кэшем `gha`, отчёт Trivy об уязвимостях HIGH/CRITICAL |
| `stack` | `docker compose up --wait` + `scripts/check_stack.py` |
| `publish` | только для тегов `v*.*.*`: публикация образа в GHCR с тегом версии и `latest` |

Локальный запуск тестов: `pip install -r requirements-dev.txt && pytest -q`.

### Kubernetes
```bash
docker build -t shelter-app:dev .
kind load docker-image shelter-app:dev            # minikube: minikube image load shelter-app:dev
kubectl apply -f k8s/
kubectl -n shelter get pods,svc,hpa
kubectl -n shelter port-forward svc/shelter-web 8084:80
kubectl -n shelter port-forward svc/minio 9000:9000    # чтобы открывались ссылки на фото
```

**Что сказать на защите.**
- Ручные `web-1` и `web-2` из Compose заменяет **Deployment** `shelter-web` с `replicas: 2`. Упавший Pod контроллер пересоздаёт сам, а реплики масштабируются командой `kubectl scale`.
- **HPA** масштабирует веб автоматически от 2 до 5 реплик по загрузке CPU. Для этого в кластере нужен metrics-server.
- Nginx-upstream заменяет **Service** (здесь типа NodePort, порт 30084). Он балансирует трафик только между подами, которые прошли `readinessProbe`. `livenessProbe` перезапускает зависший процесс.
- `.env` разделён на **ConfigMap** (адреса и имена) и **Secret** (пароли). Secret закодирован в base64, а не зашифрован. `DATABASE_URL` собирается из Secret через подстановку `$(PG_PASSWORD)`.
- `cap_drop`, `read_only` и `user` из Compose соответствуют полю `securityContext` (`runAsNonRoot`, `readOnlyRootFilesystem`, `drop: [ALL]`, seccomp `RuntimeDefault`).
