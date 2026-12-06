# AI-TAMADA — Tamada-Bot Dockerfile (Этап 19)
FROM python:3.11-slim

WORKDIR /app

# Зависимости
RUN pip install --no-cache-dir aiohttp pyyaml

# Копируем код
COPY bot.py /app/bot.py
COPY requirements.txt /app/requirements.txt

RUN pip install --no-cache-dir -r requirements.txt

EXPOSE 8091

CMD ["python", "bot.py"]
