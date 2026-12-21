FROM python:3.12-slim

WORKDIR /opt/schedule
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY schedule.py .

# gunicorn вместо встроенного dev-сервера Flask; порт из переменной WEB_PORT
ENV WEB_PORT=5000
EXPOSE 5000
CMD exec gunicorn --bind 0.0.0.0:${WEB_PORT} --workers 2 schedule:app
