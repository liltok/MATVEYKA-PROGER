## Лабораторная 2 — приют: фото в S3, балансировка, очередь задач

**Предметная область.** Животные приюта. Карточка животного хранится в PostgreSQL, его фото — в MinIO. После добавления животного фоновый воркер собирает HTML-страницу «Ищу дом» и тоже кладёт её в MinIO.

### Как выполнены пункты задания

**1. Постоянный том.**
- PostgreSQL хранит данные в томе `shelter_pg`.
- Redis тоже получил том `shelter_redis` и режим AOF, поэтому очередь задач переживает перезапуск.

**2. Загрузка в MinIO.**
- `POST /animals` принимает поля `name`, `species`, `age_months`, `story` и файл `photo` (jpeg/png/webp).
- Объект сохраняется с ключом `photos/ГГГГ/ММ/<uuid>.<ext>`.
- `GET /animals/<id>` возвращает **подписанную ссылку** на фото (presigned URL, действует 15 минут), поэтому бакет не нужно делать публичным.

**3. Балансировка и очередь.**
- Две реплики `web-1` и `web-2` описаны через `extends` от общего шаблона `app-base.yml`, так что их настройки не дублируются.
- Nginx распределяет запросы по стратегии `least_conn`.
- Очередь построена на **Redis Streams**: `XADD` → группа `card-makers` → `XREADGROUP` → `XACK`. В отличие от `LPUSH`/`BRPOP`, сообщение не теряется, если воркер упал во время обработки. Оно остаётся в списке ожидающих и будет обработано при следующем запуске.

Таблицы создаются через SQLAlchemy (`metadata.create_all`) под `pg_advisory_xact_lock`, чтобы две реплики не создавали их одновременно.

### Проверка
```bash
cp .env.example .env
docker compose up -d --build

for i in 1 2 3 4; do curl -s http://localhost:8084/node; echo; done      # web-1 / web-2

curl -s -X POST http://localhost:8084/animals \
  -F name="Бублик" -F species=dog -F age_months=27 -F story="Любит мячики" \
  -F "photo=@dog.jpg;type=image/jpeg"; echo
docker compose logs card-worker                       # «карточка cards/1.html готова»
curl -s http://localhost:8084/animals/1; echo           # photo_url — открыть в браузере
curl -s http://localhost:8084/animals/1/card -o card.html

docker compose exec redis redis-cli XINFO GROUPS shelter:events   # pending = 0

docker compose down && docker compose up -d
curl -s http://localhost:8084/animals; echo               # данные на месте
```
Консоль MinIO: http://localhost:9001, логин и пароль — `MINIO_USER` и `MINIO_PASSWORD` из `.env`.
