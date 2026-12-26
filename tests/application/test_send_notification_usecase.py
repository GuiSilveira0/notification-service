
import pytest

from application.dto.send_notification import SendNotificationCommand
from application.usecases.send_notification import SendNotificationUseCase
from domain.value_objects.channel import Channel
from infrastructure.templates.jinja_renderer import JinjaTemplateRenderer
from domain.value_objects.priority import Priority
from tests.application.fakes import FakeNotificationQueue, FakeUnitOfWork


def make_command(**overrides) -> SendNotificationCommand:
    data = {
        "recipient_name": "Maria",
        "channel": Channel.EMAIL,
        "email": "maria@exemplo.com",
        "content": "Olá, Maria!",
    }
    data.update(overrides)
    return SendNotificationCommand(**data)


@pytest.fixture
def uow():
    return FakeUnitOfWork()


@pytest.fixture
def queue():
    return FakeNotificationQueue()


@pytest.fixture
def use_case(uow, queue):
    return SendNotificationUseCase(uow, queue, JinjaTemplateRenderer())


async def test_without_schedule_is_queued_and_published(use_case, uow, queue):
    response = await use_case.execute(make_command())

    assert response.status == "queued"
    assert len(uow.committed_notifications) == 1
    assert len(queue.published) == 1


async def test_invalid_email_raises_and_nothing_is_saved_or_published(use_case, uow, queue):
    with pytest.raises(ValueError):
        await use_case.execute(make_command(email="abc"))

    assert uow.committed_notifications == []
    assert queue.published == []


async def test_response_matches_the_saved_notification(use_case, uow):
    response = await use_case.execute(make_command(priority=Priority.HIGH))

    saved = uow.committed_notifications[0]
    assert response.id == saved.id
    assert response.status == saved.status.value
    assert response.channel == "email"
    assert response.created_at == saved.created_at


async def test_saved_notification_keeps_command_data(use_case, uow):
    await use_case.execute(
        make_command(
            subject="Bem-vinda",
            priority=Priority.HIGH,
            metadata={"origem": "cadastro"},
        )
    )

    saved = uow.committed_notifications[0]
    assert saved.content == "Olá, Maria!"
    assert saved.subject == "Bem-vinda"
    assert saved.priority == Priority.HIGH
    assert saved.metadata == {"origem": "cadastro"}
    assert str(saved.recipient.email) == "maria@exemplo.com"


async def test_published_notification_is_the_one_that_was_saved(use_case, uow, queue):
    await use_case.execute(make_command())

    assert queue.published[0] is uow.committed_notifications[0]


async def test_publish_happens_after_commit(uow):
    class CheckingQueue(FakeNotificationQueue):
        async def publish(self, notification):
            self.committed_at_publish = uow.commits
            await super().publish(notification)

    queue = CheckingQueue()

    await SendNotificationUseCase(uow, queue, JinjaTemplateRenderer()).execute(make_command())

    assert queue.committed_at_publish == 1
