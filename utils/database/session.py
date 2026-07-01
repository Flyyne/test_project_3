from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from utils.config.settings import get_settings
from utils.database.database import Database
from utils.logging.logger import get_logger

logger = get_logger(__name__)

_database: Database | None = None


def configure_database(database_url: str | None = None) -> Database:
    global _database
    url = database_url or get_settings().database_url
    _database = Database(url)
    return _database


def get_database() -> Database:
    if _database is None:
        return configure_database()
    return _database


def get_engine() -> AsyncEngine:
    return get_database().engine


def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    return get_database().session_factory


def reset_database() -> None:
    global _database
    _database = None


async def dispose_database() -> None:
    global _database
    if _database is not None:
        await _database.dispose()
    _database = None


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    factory = get_async_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception as error:
            await session.rollback()
            logger.error("Ошибка в сессии БД, выполнен rollback: %s", error)
            raise
