from enum import Enum
from uuid import UUID

from application.exceptions import DeliveryError
from application.ports.notification_provider import NotificationProvider
from application.ports.retry_queue import RetryQueue
from application.ports.unit_of_work import UnitOfWork
from domain.entities.notification import Notification
from domain.value_objects.channel import Channel
from domain.value_objects.status import Status


class ProcessOutcome(Enum):
    SENT = "sent"
    RETRY_SCHEDULED = "retry_scheduled"
    DEAD_LETTERED = "dead_lettered"
    SKIPPED = "skipped"


class ProcessNotificationUseCase:

    def __init__(
        self,
        uow: UnitOfWork,
        providers: dict[Channel, NotificationProvider],
        retry_queue: RetryQueue,
        backoff_base: int = 2,
        initial_delay: int = 1,
    ):
        self._uow = uow
        self._providers = providers
        self._retry_queue = retry_queue
        self._backoff_base = backoff_base
        self._initial_delay = initial_delay

    async def execute(self, notification_id: UUID) -> ProcessOutcome:
        notification = await self._start_processing(notification_id)
        if notification is None:
            return ProcessOutcome.SKIPPED

        try:
            await self._deliver(notification)
        except Exception as error:
            reason = str(error) or type(error).__name__
            return await self._handle_failure(notification, reason)

        async with self._uow:
            notification.mark_as_sent()
            await self._uow.notifications.save(notification)
            await self._uow.commit()
        return ProcessOutcome.SENT

    async def _start_processing(self, notification_id: UUID) -> Notification | None:
        async with self._uow:
            notification = await self._uow.notifications.get_by_id(notification_id)
            if notification is None:
                return None

            if notification.status == Status.FAILED:
                if not notification.can_retry():
                    return None
                notification.retry()

            if notification.status != Status.QUEUED:
                return None

            notification.mark_as_processing()
            await self._uow.notifications.save(notification)
            await self._uow.commit()
        return notification

    async def _deliver(self, notification: Notification) -> None:
        provider = self._providers.get(notification.channel)
        if provider is None:
            raise DeliveryError(f"Nenhum provider configurado para o canal {notification.channel.value}")
        await provider.send(notification)

    async def _handle_failure(self, notification: Notification, reason: str) -> ProcessOutcome:
        async with self._uow:
            notification.mark_as_failed(reason)
            await self._uow.notifications.save(notification)
            await self._uow.commit()

        if notification.can_retry():
            delay = self._initial_delay * self._backoff_base ** (notification.attempts - 1)
            await self._retry_queue.schedule_retry(notification, delay)
            return ProcessOutcome.RETRY_SCHEDULED

        await self._retry_queue.dead_letter(notification, reason)
        return ProcessOutcome.DEAD_LETTERED
