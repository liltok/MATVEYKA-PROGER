# Облачные технологии: лабораторные 1–3 — «Приют для животных»

| Каталог | Что внутри |
|---|---|
| `01-schedule` | расписание приюта (Flask + gunicorn), конфигурация из .env, «табло» на alpine/wget во внутренней сети |
| `02-shelter` | карточки животных: PostgreSQL + том, фото в MinIO (presigned URL), 2 реплики за nginx, очередь Redis Streams |
| `03-shelter-final` | итог: structlog JSON-логи, /healthcheck/live и /ready, non-root, pytest, GitHub Actions, Kubernetes + HPA |

В каждом каталоге — README с командами. Первый шаг везде: `cp .env.example .env`.
