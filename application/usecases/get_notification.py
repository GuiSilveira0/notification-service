from uuid import UUID

from application.dto.get_notification import NotificationDetails
from application.exceptions import NotificationNotFound
from application.ports.unit_of_work import UnitOfWork


class GetNotificationUseCase:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def execute(self, notification_id: UUID) -> NotificationDetails:
        async with self._uow:
            notification = await self._uow.notifications.get_by_id(notification_id)

        if notification is None:
            raise NotificationNotFound(notification_id)

        return NotificationDetails.from_entity(notification)
