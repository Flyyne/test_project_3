.PHONY: install test lint format migrate up down logs api consumer outbox

install:
	poetry install

test:
	poetry run pytest -v --cov=utils --cov-report=term-missing

lint:
	poetry run black --check .
	poetry run isort --check-only .
	poetry run mypy utils main.py consumer_main.py outbox_main.py

format:
	poetry run black .
	poetry run isort .

migrate:
	poetry run alembic upgrade head

migrate-create:
	poetry run alembic revision --autogenerate -m "$(msg)"

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

api:
	poetry run uvicorn main:create_app --factory --reload --host 0.0.0.0 --port 8000

consumer:
	poetry run python consumer_main.py

outbox:
	poetry run python outbox_main.py
