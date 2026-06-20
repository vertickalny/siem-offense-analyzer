# Используем легкий официальный образ Python
FROM python:3.11-slim

WORKDIR /app

# Устанавливаем базовые системные зависимости для компиляции некоторых пакетов
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Копируем и устанавливаем зависимости
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# КЛЮЧЕВАЯ ФИШКА: Скачиваем модель эмбеддингов на этапе сборки, 
# чтобы контейнер не тратил на это время при запуске
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"

# Копируем исходный код
COPY . .

# Открываем порт для FastAPI
EXPOSE 8000

# Запускаем сервер
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
