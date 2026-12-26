import pytest

from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.entities.template import Template
from domain.value_objects.channel import Channel
from domain.value_objects.email_address import EmailAddress
from domain.value_objects.priority import Priority
from infrastructure.persistence.sql_notification_repository import SqlNotificationRepository
from infrastructure.persistence.sql_unit_of_work import SqlUnitOfWork


def make_notification() -> Notification:
    return Notification(
        recipient=Recipient(
            name="Maria",
            metadata={},
            email=EmailAddress("maria@example.com"),
        ),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá, Maria!",
    )


async def find_in_new_session(session_factory, notification_id):
    async with session_factory() as session:
        return await SqlNotificationRepository(session).get_by_id(notification_id)


async def test_commit_persists_notification(session_factory, created_ids):
    notification = make_notification()
    created_ids.append(notification.id)

    async with SqlUnitOfWork(session_factory) as uow:
        await uow.notifications.save(notification)
        await uow.commit()

    found = await find_in_new_session(session_factory, notification.id)
    assert found is not None
    assert found.id == notification.id


async def test_without_commit_nothing_is_persisted(session_factory, created_ids):
    notification = make_notification()
    created_ids.append(notification.id)

    async with SqlUnitOfWork(session_factory) as uow:
        await uow.notifications.save(notification)

    assert await find_in_new_session(session_factory, notification.id) is None


async def test_exception_inside_block_rolls_back_and_propagates(session_factory, created_ids):
    notification = make_notification()
    created_ids.append(notification.id)

    with pytest.raises(RuntimeError):
        async with SqlUnitOfWork(session_factory) as uow:
            await uow.notifications.save(notification)
            raise RuntimeError("falha no meio")

    assert await find_in_new_session(session_factory, notification.id) is None


async def test_one_commit_covers_notification_and_template(
    session_factory, created_ids, created_template_ids
):
    notification = make_notification()
    template = Template(name=f"uow-{notification.id}", channel=Channel.EMAIL, body_template="Olá")
    created_ids.append(notification.id)
    created_template_ids.append(template.id)

    async with SqlUnitOfWork(session_factory) as uow:
        await uow.notifications.save(notification)
        await uow.templates.save(template)
        await uow.commit()

    async with SqlUnitOfWork(session_factory) as uow:
        assert await uow.notifications.get_by_id(notification.id) is not None
        assert await uow.templates.get_by_id(template.id) is not None
