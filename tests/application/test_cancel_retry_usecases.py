import uuid

import pytest

from application.exceptions import InvalidNotificationState, NotificationNotFound
from application.usecases.cancel_notification import CancelNotificationUseCase
from application.usecases.retry_notification import RetryNotificationUseCase
from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority
from tests.application.fakes import FakeNotificationQueue, FakeUnitOfWork


@pytest.fixture
def uow():
    return FakeUnitOfWork()


@pytest.fixture
def queue():
    return FakeNotificationQueue()


def make_notification(**overrides) -> Notification:
    return Notification(
        recipient=Recipient(name="Maria", metadata={}),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá",
        **overrides,
    )


async def store(uow, notification: Notification) -> Notification:
    async with uow:
        await uow.notifications.save(notification)
        await uow.commit()
    return notification


def failed(max_attempts: int = 3, attempts: int = 1) -> Notification:
    notification = make_notification(max_attempts=max_attempts)
    notification.mark_as_queued()
    for _ in range(attempts):
        notification.mark_as_processing()
        notification.mark_as_failed("erro")
        if notification.attempts < attempts:
            notification.retry()
    return notification



async def test_cancel_pending_notification(uow):
    notification = await store(uow, make_notification())

    details = await CancelNotificationUseCase(uow).execute(notification.id)

    assert details.status == "cancelled"
    assert uow.committed_notifications[0].status.value == "cancelled"


async def test_cancel_queued_notification(uow):
    notification = make_notification()
    notification.mark_as_queued()
    await store(uow, notification)

    details = await CancelNotificationUseCase(uow).execute(notification.id)

    assert details.status == "cancelled"


async def test_cancel_sent_notification_is_invalid_and_not_changed(uow):
    notification = make_notification()
    notification.mark_as_queued()
    notification.mark_as_processing()
    notification.mark_as_sent()
    await store(uow, notification)

    with pytest.raises(InvalidNotificationState):
        await CancelNotificationUseCase(uow).execute(notification.id)

    assert uow.committed_notifications[0].status.value == "sent"


async def test_cancel_unknown_notification(uow):
    with pytest.raises(NotificationNotFound):
        await CancelNotificationUseCase(uow).execute(uuid.uuid4())



async def test_retry_failed_notification_queues_and_publishes(uow, queue):
    notification = await store(uow, failed())

    details = await RetryNotificationUseCase(uow, queue).execute(notification.id)

    assert details.status == "queued"
    assert uow.committed_notifications[0].status.value == "queued"
    assert len(queue.published) == 1


async def test_retry_is_refused_when_attempts_are_exhausted(uow, queue):
    notification = await store(uow, failed(max_attempts=1, attempts=1))

    with pytest.raises(InvalidNotificationState):
        await RetryNotificationUseCase(uow, queue).execute(notification.id)

    assert queue.published == []
    assert uow.committed_notifications[0].status.value == "failed"


async def test_retry_is_refused_when_not_failed(uow, queue):
    notification = make_notification()
    notification.mark_as_queued()
    await store(uow, notification)

    with pytest.raises(InvalidNotificationState):
        await RetryNotificationUseCase(uow, queue).execute(notification.id)

    assert queue.published == []


async def test_retry_unknown_notification(uow, queue):
    with pytest.raises(NotificationNotFound):
        await RetryNotificationUseCase(uow, queue).execute(uuid.uuid4())
