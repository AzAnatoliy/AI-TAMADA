#!/bin/bash
# ============================================================
# AI-TAMADA — Загрузка и создание всех моделей Ollama
# Этап 1: Мозг
#
# Запуск (с хоста Windows, через Docker):
#   docker exec -it tamada-ollama bash /config/pull-models.sh
#
# Или вручную построчно:
#   docker exec tamada-ollama ollama pull qwen2.5:7b
#   ...
# ============================================================
set -e

echo "========================================"
echo "  AI-TAMADA: Загрузка моделей (Этап 1)"
echo "  RTX 3080 / 10 GB VRAM"
echo "========================================"
echo ""

# --- 1. Основные LLM (5 GB каждая при Q4_K_M) ---
echo "[1/7] qwen2.5:7b (Тамада-Исполнитель, ~5 GB)..."
ollama pull qwen2.5:7b

echo "[2/7] qwen2.5-coder:7b (Тамада-Строитель, ~5 GB)..."
ollama pull qwen2.5-coder:7b

# --- 2. Vision (анализ камер, ~5 GB) ---
echo "[3/7] qwen2.5vl:7b (анализ сцен, ~5 GB)..."
ollama pull qwen2.5vl:7b

# --- 3. Embeddings (для Qdrant, ~274 MB) ---
echo "[4/7] nomic-embed-text (эмбеддинги, ~274 MB)..."
ollama pull nomic-embed-text

# --- 4. Создание кастомных моделей с Протоколом выживания ---
echo ""
echo "[5/7] Создание модели 'tamada' (Исполнитель)..."
ollama create tamada -f /config/Modelfile.tamada

echo "[6/7] Создание модели 'tamada-coder' (Строитель)..."
ollama create tamada-coder -f /config/Modelfile.tamada-coder

# --- 5. Проверка ---
echo ""
echo "[7/7] Проверка установленных моделей:"
echo "----------------------------------------"
ollama list

echo ""
echo "========================================"
echo "  Готово! Модели загружены."
echo "========================================"
echo ""
echo "Бюджет VRAM (10 GB):"
echo "  tamada (5 GB) + tamada-coder (5 GB) = 10 GB — МАКСИМУМ"
echo "  qwen2.5vl:7b и tamada-coder — mutually exclusive"
echo "  nomic-embed-text (274 MB) — всегда в памяти"
echo ""
echo "Тест:"
echo "  curl http://localhost:11434/api/generate -d '{\"model\": \"tamada\", \"prompt\": \"Привет, Тамада!\"}'"
