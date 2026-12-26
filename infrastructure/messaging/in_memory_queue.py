from application.ports.notification_queue import NotificationQueue
from domain.entities.notification import Notification


class InMemoryNotificationQueue(NotificationQueue):

    def __init__(self):
        self._messages: list[Notification] = []

    async def publish(self, notification: Notification) -> None:
        self._messages.append(notification)

    @property
    def size(self) -> int:
        return len(self._messages)
