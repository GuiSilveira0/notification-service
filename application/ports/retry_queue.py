from abc import ABC, abstractmethod

from domain.entities.notification import Notification


class RetryQueue(ABC):
    @abstractmethod
    async def schedule_retry(self, notification: Notification, delay_seconds: int) -> None:
        pass

    @abstractmethod
    async def dead_letter(self, notification: Notification, reason: str) -> None:
        pass
