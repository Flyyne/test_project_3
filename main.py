from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator
from fastapi import FastAPI
from utils.api.routes import router
from utils.config.settings import Settings, get_settings
from utils.database.session import configure_database, dispose_database
from utils.logging.logger import get_logger, setup_logging

logger = get_logger(__name__)


def validate_settings_at_startup() -> Settings:
    settings = get_settings()
    logger.info("Настройки приложения успешно загружены")
    return settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = validate_settings_at_startup()
    configure_database(settings.database_url)
    logger.info("API-сервис запущен")
    try:
        yield
    finally:
        with suppress(Exception):
            await dispose_database()
        logger.info("API-сервис остановлен")


def create_app() -> FastAPI:
    setup_logging()
    application = FastAPI(
        title="Payment Service",
        description="Микросервис асинхронной обработки платежей",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.include_router(router)
    return application


def run_api() -> None:
    import uvicorn

    validate_settings_at_startup()
    uvicorn.run("main:create_app", factory=True, host="0.0.0.0", port=8000)


app = create_app()

if __name__ == "__main__":
    run_api()
