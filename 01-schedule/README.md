## Лабораторная 1 — расписание приюта

**Сервис.** Flask-приложение под gunicorn составляет план прогулок собак по числу волонтёров. Учитываются длительность прогулки и лимит собак на одного волонтёра.

**Что сделано по заданию.**
- *Контейнеризация:* `web/Dockerfile`.
- *Конфигурация через `.env`:* `SHELTER_NAME`, `OPEN_AT`, `WALK_MINUTES`, `DOGS_PER_VOLUNTEER`, `WEB_PORT`, `PUBLISHED_PORT`, `STAFF_CODE` (секрет). Значения по умолчанию в коде не содержат секретов.
- *Внутренняя сеть:* контейнер `volunteer-board` на образе `alpine` через `wget` запрашивает `http://schedule-web:5000/plan` по имени сервиса в сети `shelter-net` и выводит полученный план в лог.

**Запуск.**
```bash
cp .env.example .env
docker compose up -d --build
docker compose logs volunteer-board
curl "http://localhost:8083/plan?volunteers=3"
curl "http://localhost:8083/staff/contacts?code=replace-me"
docker compose down
```
