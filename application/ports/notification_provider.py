from abc import ABC, abstractmethod

from domain.entities.notification import Notification
from domain.value_objects.channel import Channel


class NotificationProvider(ABC):

    channel: Channel

    @abstractmethod
    async def send(self, notification: Notification) -> None:
        pass
