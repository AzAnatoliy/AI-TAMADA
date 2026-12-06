# AI-TAMADA — Sync-Service Dockerfile (Этап 21)
FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir aiohttp

COPY server.py /app/server.py

EXPOSE 7890 7891

CMD ["python", "server.py"]
