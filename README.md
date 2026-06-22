# SIEM Offense Analyzer

Сервис для автоматического триажа инцидентов безопасности из SIEM на основе RAG + LLM. Принимает JSON-объект оффенса, ищет релевантный контекст в локальной базе знаний и возвращает структурированный анализ.

## Как это работает

1. При запуске сервис сканирует markdown/txt файлы (плейбуки, классификации активов, threat intel) и индексирует их в **ChromaDB** с помощью локальной мультиязычной модели эмбеддингов `intfloat/multilingual-e5-small`.
2. При получении оффенса достает наиболее релевантные фрагменты из базы знаний через семантический поиск.
3. Данные оффенса + найденный контекст передаются в LLM, которая возвращает структурированный JSON-отчёт.

## Структура проекта

```
config.py          — настройки приложения (загружаются из .env)
vector_store.py    — чанкинг документов, ChromaDB, локальные эмбеддинги
service.py         — FastAPI, Pydantic-модели, клиенты для LLM
main.py            — точка входа (сервер или CLI-режим)
test_analyzer.py   — базовый тест эндпоинта
Dockerfile         — сборка контейнера
```

## Установка

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Откройте `.env` и выберите провайдера LLM.

### Вариант А: Google Gemini (облако)

Получите бесплатный ключ на [aistudio.google.com](https://aistudio.google.com/) и укажите:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=ваш_ключ
GEMINI_MODEL=gemini-2.5-flash
```

### Вариант Б: Ollama (локально)

Установите [Ollama](https://ollama.com), скачайте модель:

```bash
ollama pull qwen2.5:1.5b
```

Укажите в `.env`:

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:1.5b
```

## Запуск

**CLI-режим** (анализ одного файла без поднятия сервера):

```bash
python3 main.py --file Offense
```

**Режим сервера:**

```bash
python3 main.py
```

Сервис будет доступен по адресу `http://127.0.0.1:8000`.  
Swagger-документация: `http://127.0.0.1:8000/docs`

Пример запроса:

```bash
curl -X POST -H "Content-Type: application/json" -d @Offense http://127.0.0.1:8000/analyze
```

**Тесты:**

```bash
pip install httpx
python3 test_analyzer.py
```

#### Результат(Вариант Б)
```bash
{
  "summary": "Инцидент связан с атакой на хост PROD_SERVERS, используя Tor-exit-node для входа в систему.",
  "classification": "TP",
  "justification": "Согласно правилам классификации, инцидент соответствует критическому TP. Источник с Tor-exit-node (185.220.101.47) и успешный вход в систему (outcome=success) подтверждают это.",
  "recommended_action": "Эскалация на уровень INCIDENT, а также проведение дополнительных проверок для уточнения причины входа через Tor-exit-node.",
  "confidence_score": "High"
}
```

## Docker

```bash
docker build -t siem-analyzer .
docker run -d -p 8000:8000 --env-file .env siem-analyzer
```

При использовании Ollama на Mac укажите в `.env`:
```env
OLLAMA_BASE_URL=http://host.docker.internal:11434
```
и добавьте флаг `--add-host=host.docker.internal:host-gateway` к команде запуска.
