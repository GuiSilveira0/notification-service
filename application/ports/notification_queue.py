from abc import ABC, abstractmethod
from domain.entities.notification import Notification


class NotificationQueue(ABC):
    @abstractmethod
    async def publish(self, notification: Notification) -> None:
        pass