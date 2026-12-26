import pytest

from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.entities.template import Template
from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority
from tests.application.fakes import FakeNotificationQueue, FakeUnitOfWork


def make_notification() -> Notification:
    return Notification(
        recipient=Recipient(name="Maria", metadata={}),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá",
    )


def make_template(name: str = "boas-vindas") -> Template:
    return Template(name=name, channel=Channel.EMAIL, body_template="Olá {{ nome }}")


async def test_fake_queue_starts_empty():
    queue = FakeNotificationQueue()

    assert queue.published == []


async def test_fake_queue_records_published_notifications():
    queue = FakeNotificationQueue()
    first = make_notification()
    second = make_notification()

    await queue.publish(first)
    await queue.publish(second)

    assert queue.published == [first, second]


async def test_uow_save_without_commit_is_not_persisted():
    uow = FakeUnitOfWork()

    async with uow:
        await uow.notifications.save(make_notification())

    assert uow.committed_notifications == []


async def test_uow_save_then_commit_is_persisted():
    uow = FakeUnitOfWork()
    notification = make_notification()

    async with uow:
        await uow.notifications.save(notification)
        await uow.commit()

    assert uow.committed_notifications == [notification]
    assert uow.commits == 1


async def test_uow_reads_its_own_pending_writes():
    uow = FakeUnitOfWork()
    notification = make_notification()

    async with uow:
        await uow.notifications.save(notification)

        assert await uow.notifications.get_by_id(notification.id) is notification


async def test_uow_rolls_back_when_block_raises():
    uow = FakeUnitOfWork()

    with pytest.raises(RuntimeError):
        async with uow:
            await uow.notifications.save(make_notification())
            raise RuntimeError("falha no meio")

    assert uow.committed_notifications == []
    assert uow.rollbacks == 1


async def test_uow_commit_covers_both_repositories():
    uow = FakeUnitOfWork()
    notification = make_notification()
    template = make_template()

    async with uow:
        await uow.notifications.save(notification)
        await uow.templates.save(template)
        await uow.commit()

    assert uow.committed_notifications == [notification]
    assert uow.committed_templates == [template]


async def test_template_repository_lookup_by_name_and_delete():
    uow = FakeUnitOfWork()
    template = make_template("promo")

    async with uow:
        await uow.templates.save(template)
        await uow.commit()

        assert await uow.templates.get_by_name("promo") is template
        assert await uow.templates.get_by_name("outro") is None

        await uow.templates.delete(template.id)
        assert await uow.templates.get_by_id(template.id) is None
        await uow.commit()

    assert uow.committed_templates == []
