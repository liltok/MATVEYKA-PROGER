FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /code

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY shelter/ ./shelter/

EXPOSE 8000
# по умолчанию — веб; воркер запускается той же картинкой с другой командой
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "shelter.wsgi:app"]
