from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

SUPPORTED_DATABASE_SCHEMES = ("postgresql+asyncpg", "sqlite+aiosqlite")


class Database:
    def __init__(self, database_url: str) -> None:
        self._validate_database_url(database_url)
        self._engine: AsyncEngine = create_async_engine(database_url, echo=False)
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self._engine,
            expire_on_commit=False,
        )

    @property
    def engine(self) -> AsyncEngine:
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        return self._session_factory

    async def dispose(self) -> None:
        await self._engine.dispose()

    @staticmethod
    def _validate_database_url(database_url: str) -> None:
        if not database_url.strip():
            raise ValueError("DATABASE_URL не может быть пустым")
        if not any(
                database_url.startswith(scheme) for scheme in SUPPORTED_DATABASE_SCHEMES
        ):
            raise ValueError(
                f"DATABASE_URL должен начинаться с одного из: {', '.join(SUPPORTED_DATABASE_SCHEMES)}"
            )
