FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Системный пользователь без shell и домашнего каталога
RUN addgroup --system --gid 2000 keeper \
 && adduser --system --uid 2000 --ingroup keeper --no-create-home --disabled-login keeper

WORKDIR /code
COPY requirements.txt .
RUN pip install -r requirements.txt

# Код принадлежит root: процесс keeper может его читать, но не изменить
COPY gunicorn.conf.py .
COPY shelter/ ./shelter/

USER keeper:keeper
EXPOSE 8000
STOPSIGNAL SIGTERM
CMD ["gunicorn", "--config", "gunicorn.conf.py", "shelter.wsgi:app"]
