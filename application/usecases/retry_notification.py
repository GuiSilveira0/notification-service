from uuid import UUID

from application.dto.get_notification import NotificationDetails
from application.exceptions import InvalidNotificationState, NotificationNotFound
from application.ports.notification_queue import NotificationQueue
from application.ports.unit_of_work import UnitOfWork


class RetryNotificationUseCase:

    def __init__(self, uow: UnitOfWork, queue: NotificationQueue):
        self._uow = uow
        self._queue = queue

    async def execute(self, notification_id: UUID) -> NotificationDetails:
        async with self._uow:
            notification = await self._uow.notifications.get_by_id(notification_id)
            if notification is None:
                raise NotificationNotFound(notification_id)

            try:
                notification.retry()
            except ValueError as error:
                raise InvalidNotificationState(str(error)) from error

            await self._uow.notifications.save(notification)
            await self._uow.commit()

        await self._queue.publish(notification)
        return NotificationDetails.from_entity(notification)
