from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from application.ports.unit_of_work import UnitOfWork
from infrastructure.persistence.sql_notification_repository import SqlNotificationRepository
from infrastructure.persistence.sql_template_repository import SqlTemplateRepository

class SqlUnitOfWork(UnitOfWork):
      def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        self._session_factory = session_factory
  
      async def __aenter__(self):
        self._session = self._session_factory()
        self.notifications = SqlNotificationRepository(self._session)
        self.templates = SqlTemplateRepository(self._session)
        return self
  
      async def __aexit__(self, exc_type, exc, tb):
        await super().__aexit__(exc_type, exc, tb)
        await self._session.close()
  
      async def commit(self) -> None:
        await self._session.commit()
  
      async def rollback(self) -> None:
        await self._session.rollback()