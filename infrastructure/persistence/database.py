from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from infrastructure.config import get_environment_variable

settings = get_environment_variable()
engine = create_async_engine(settings.DATABASE_URL, echo=settings.SQL_ECHO)
async_session = async_sessionmaker(engine, expire_on_commit=False)
