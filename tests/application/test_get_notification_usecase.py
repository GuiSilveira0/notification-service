import uuid

import pytest

from application.dto.send_notification import SendNotificationCommand
from application.exceptions import NotificationNotFound
from application.usecases.get_notification import GetNotificationUseCase
from application.usecases.send_notification import SendNotificationUseCase
from domain.value_objects.channel import Channel
from infrastructure.templates.jinja_renderer import JinjaTemplateRenderer
from domain.value_objects.priority import Priority
from tests.application.fakes import FakeNotificationQueue, FakeUnitOfWork


@pytest.fixture
def uow():
    return FakeUnitOfWork()


async def send(uow, **overrides):
    data = {
        "recipient_name": "Maria",
        "channel": Channel.EMAIL,
        "email": "maria@exemplo.com",
        "content": "Olá, Maria!",
        "subject": "Bem-vinda",
        "priority": Priority.HIGH,
    }
    data.update(overrides)
    return await SendNotificationUseCase(uow, FakeNotificationQueue(), JinjaTemplateRenderer()).execute(
        SendNotificationCommand(**data)
    )


async def test_returns_details_of_existing_notification(uow):
    sent = await send(uow)

    details = await GetNotificationUseCase(uow).execute(sent.id)

    assert details.id == sent.id
    assert details.status == "queued"
    assert details.channel == "email"
    assert details.priority == "high"
    assert details.recipient_name == "Maria"
    assert details.subject == "Bem-vinda"
    assert details.content == "Olá, Maria!"
    assert details.attempts == 0
    assert details.max_attempts == 3
    assert details.sent_at is None
    assert details.failed_at is None
    assert details.failure_reason is None


async def test_unknown_id_raises_not_found(uow):
    missing_id = uuid.uuid4()

    with pytest.raises(NotificationNotFound) as error:
        await GetNotificationUseCase(uow).execute(missing_id)

    assert error.value.notification_id == missing_id


async def test_uncommitted_notification_is_not_visible(uow):
    from domain.entities.notification import Notification
    from domain.entities.recipient import Recipient

    notification = Notification(
        recipient=Recipient(name="Maria", metadata={}),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá",
    )
    async with uow:
        await uow.notifications.save(notification)

    with pytest.raises(NotificationNotFound):
        await GetNotificationUseCase(uow).execute(notification.id)
