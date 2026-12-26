from abc import ABC, abstractmethod
from domain.repositories.notification_repository import NotificationRepository
from domain.repositories.template_repository import TemplateRepository


class UnitOfWork(ABC):
    notifications: NotificationRepository
    templates: TemplateRepository

    @abstractmethod
    async def commit(self) -> None:
        pass

    @abstractmethod
    async def rollback(self) -> None:
        pass

    async def __aenter__(self):
      return self
  
    async def __aexit__(self, exc_type, exc, tb):
      await self.rollback()