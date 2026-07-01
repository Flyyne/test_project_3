# Payment Service

Микросервис для асинхронной обработки платежей с гарантированной доставкой событий через Outbox pattern, RabbitMQ и webhook-уведомлениями.

## Архитектура

```
Client → API (FastAPI) → PostgreSQL (payments + outbox)
                              ↓
              Outbox Worker (singleton) → RabbitMQ (payments.new)
                                              ↓
                                        Consumer → Payment Gateway (эмуляция)
                                              ↓
                                        PostgreSQL (update status)
                                              ↓
                                        Webhook → Client URL
```

## Стек

- FastAPI + Pydantic v2
- SQLAlchemy 2.0 (async)
- PostgreSQL
- RabbitMQ (FastStream)
- Alembic
- Docker + docker-compose

## Быстрый старт (Docker)

```bash
docker compose up --build -d
```

Сервисы:
- **API**: http://localhost:8000
- **Swagger**: http://localhost:8000/docs
- **RabbitMQ Management**: http://localhost:15672 (guest/guest)
- **PostgreSQL**: localhost:5432 (postgres/postgres)

## Локальный запуск

### Требования

- Python 3.10
- Poetry
- PostgreSQL 16
- RabbitMQ 3.13

### Установка

```bash
poetry install
cp .env.example .env
```

### Миграции

```bash
make migrate
```

### Запуск API

```bash
make api
```

### Запуск Outbox Worker

```bash
make outbox
```

### Запуск Consumer

```bash
make consumer
```

## Makefile-команды

| Команда | Описание |
|---------|----------|
| `make install` | Установка зависимостей через Poetry |
| `make test` | Запуск тестов с покрытием |
| `make lint` | Проверка black, isort, mypy |
| `make format` | Автоформатирование кода |
| `make migrate` | Применение миграций Alembic |
| `make up` | Запуск всех сервисов в Docker |
| `make down` | Остановка Docker-сервисов |
| `make logs` | Просмотр логов контейнеров |
| `make api` | Локальный запуск API |
| `make consumer` | Локальный запуск consumer |

## API

Все эндпоинты требуют заголовок `X-API-Key: secret-api-key`.

### Создание платежа

```bash
curl -X POST http://localhost:8000/api/v1/payments \
  -H "Content-Type: application/json" \
  -H "X-API-Key: secret-api-key" \
  -H "Idempotency-Key: order-123-unique-key" \
  -d '{
    "amount": "1500.00",
    "currency": "RUB",
    "description": "Оплата заказа #123",
    "metadata": {"order_id": "123"},
    "webhook_url": "https://webhook.site/your-unique-id"
  }'
```

Ответ `202 Accepted`:

```json
{
  "payment_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "created_at": "2026-06-22T12:00:00Z"
}
```

### Получение платежа

```bash
curl http://localhost:8000/api/v1/payments/{payment_id} \
  -H "X-API-Key: secret-api-key"
```

### Webhook-уведомление

После обработки consumer отправляет POST на `webhook_url`:

```json
{
  "payment_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "succeeded",
  "amount": "1500.00",
  "currency": "RUB",
  "processed_at": "2026-06-22T12:00:05Z"
}
```

## Гарантии доставки

- **Outbox pattern** — событие сохраняется в БД в одной транзакции с платежом, затем публикуется в RabbitMQ
- **Idempotency-Key** — повторный запрос с тем же ключом возвращает существующий платёж
- **Retry** — 3 попытки отправки webhook с экспоненциальной задержкой (1s, 2s, 4s)
- **Dead Letter Queue** — сообщения, не обработанные после 3 попыток, попадают в `payments.new.dlq`

## Тестирование

```bash
make test
```

## Переменные окружения

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `API_KEY` | `secret-api-key` | Статический API-ключ |
| `DATABASE_URL` | `postgresql+asyncpg://...` | URL подключения к PostgreSQL |
| `RABBITMQ_URL` | `amqp://guest:guest@...` | URL подключения к RabbitMQ |
| `OUTBOX_POLL_INTERVAL` | `1.0` | Интервал опроса outbox (сек) |
| `WEBHOOK_MAX_RETRIES` | `3` | Макс. попыток отправки webhook |
| `CONSUMER_MAX_RETRIES` | `3` | Макс. попыток обработки сообщения |
