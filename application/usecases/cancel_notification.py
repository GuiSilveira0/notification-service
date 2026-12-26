from uuid import UUID

from application.dto.get_notification import NotificationDetails
from application.exceptions import InvalidNotificationState, NotificationNotFound
from application.ports.unit_of_work import UnitOfWork


class CancelNotificationUseCase:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def execute(self, notification_id: UUID) -> NotificationDetails:
        async with self._uow:
            notification = await self._uow.notifications.get_by_id(notification_id)
            if notification is None:
                raise NotificationNotFound(notification_id)

            try:
                notification.cancel()
            except ValueError as error:
                raise InvalidNotificationState(str(error)) from error

            await self._uow.notifications.save(notification)
            await self._uow.commit()

        return NotificationDetails.from_entity(notification)
