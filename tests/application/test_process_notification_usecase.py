import uuid

import pytest

from application.exceptions import DeliveryError
from application.usecases.process_notification import ProcessNotificationUseCase, ProcessOutcome
from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.channel import Channel
from domain.value_objects.email_address import EmailAddress
from domain.value_objects.priority import Priority
from tests.application.fakes import FakeProvider, FakeRetryQueue, FakeUnitOfWork, always_failing


@pytest.fixture
def uow():
    return FakeUnitOfWork()


@pytest.fixture
def retry_queue():
    return FakeRetryQueue()


def make_use_case(uow, provider, retry_queue, **kwargs):
    return ProcessNotificationUseCase(
        uow=uow,
        providers={provider.channel: provider},
        retry_queue=retry_queue,
        **kwargs,
    )


def make_queued(max_attempts: int = 3) -> Notification:
    notification = Notification(
        recipient=Recipient(name="Maria", metadata={}, email=EmailAddress("maria@exemplo.com")),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá",
        max_attempts=max_attempts,
    )
    notification.mark_as_queued()
    return notification


async def store(uow, notification: Notification) -> Notification:
    async with uow:
        await uow.notifications.save(notification)
        await uow.commit()
    return notification


def stored(uow) -> Notification:
    return uow.committed_notifications[0]


async def test_successful_delivery_marks_as_sent(uow, retry_queue):
    provider = FakeProvider()
    notification = await store(uow, make_queued())

    outcome = await make_use_case(uow, provider, retry_queue).execute(notification.id)

    assert outcome == ProcessOutcome.SENT
    assert stored(uow).status.value == "sent"
    assert stored(uow).attempts == 1
    assert stored(uow).sent_at is not None
    assert len(provider.sent) == 1
    assert retry_queue.retries == [] and retry_queue.dead_letters == []


async def test_failure_with_attempts_left_schedules_retry_with_initial_delay(uow, retry_queue):
    notification = await store(uow, make_queued(max_attempts=3))

    outcome = await make_use_case(uow, always_failing(reason="smtp fora"), retry_queue).execute(
        notification.id
    )

    assert outcome == ProcessOutcome.RETRY_SCHEDULED
    assert stored(uow).status.value == "failed"
    assert stored(uow).failure_reason == "smtp fora"
    assert [delay for _, delay in retry_queue.retries] == [1]
    assert retry_queue.dead_letters == []


async def test_backoff_grows_exponentially_across_attempts(uow, retry_queue):
    notification = await store(uow, make_queued(max_attempts=4))
    use_case = make_use_case(
        uow, always_failing(), retry_queue, backoff_base=2, initial_delay=3
    )

    outcomes = [await use_case.execute(notification.id) for _ in range(4)]

    assert outcomes == [
        ProcessOutcome.RETRY_SCHEDULED,
        ProcessOutcome.RETRY_SCHEDULED,
        ProcessOutcome.RETRY_SCHEDULED,
        ProcessOutcome.DEAD_LETTERED,
    ]
    assert [delay for _, delay in retry_queue.retries] == [3, 6, 12]


async def test_exhausted_attempts_go_to_dead_letter_queue(uow, retry_queue):
    notification = await store(uow, make_queued(max_attempts=2))
    use_case = make_use_case(uow, always_failing(reason="sempre falha"), retry_queue)

    first = await use_case.execute(notification.id)
    second = await use_case.execute(notification.id)

    assert (first, second) == (ProcessOutcome.RETRY_SCHEDULED, ProcessOutcome.DEAD_LETTERED)
    assert stored(uow).status.value == "failed"
    assert stored(uow).attempts == 2
    assert [reason for _, reason in retry_queue.dead_letters] == ["sempre falha"]


async def test_recovers_when_a_later_attempt_succeeds(uow, retry_queue):
    provider = FakeProvider(failures=[DeliveryError("1a falha"), DeliveryError("2a falha")])
    notification = await store(uow, make_queued(max_attempts=3))
    use_case = make_use_case(uow, provider, retry_queue)

    outcomes = [await use_case.execute(notification.id) for _ in range(3)]

    assert outcomes == [
        ProcessOutcome.RETRY_SCHEDULED,
        ProcessOutcome.RETRY_SCHEDULED,
        ProcessOutcome.SENT,
    ]
    assert stored(uow).status.value == "sent"
    assert stored(uow).attempts == 3
    assert stored(uow).failure_reason is None
    assert retry_queue.dead_letters == []


async def test_unexpected_provider_exception_is_treated_as_failure(uow, retry_queue):
    provider = FakeProvider(failures=[RuntimeError("bug no provider")])
    notification = await store(uow, make_queued())

    outcome = await make_use_case(uow, provider, retry_queue).execute(notification.id)

    assert outcome == ProcessOutcome.RETRY_SCHEDULED
    assert stored(uow).status.value == "failed"
    assert "bug no provider" in stored(uow).failure_reason


async def test_missing_provider_for_channel_is_a_failure(uow, retry_queue):
    other_channel_provider = FakeProvider(channel=Channel.WEBHOOK)
    notification = await store(uow, make_queued())

    outcome = await make_use_case(uow, other_channel_provider, retry_queue).execute(notification.id)

    assert outcome == ProcessOutcome.RETRY_SCHEDULED
    assert "provider" in stored(uow).failure_reason


async def test_cancelled_notification_is_skipped(uow, retry_queue):
    provider = FakeProvider()
    notification = make_queued()
    notification.cancel()
    await store(uow, notification)

    outcome = await make_use_case(uow, provider, retry_queue).execute(notification.id)

    assert outcome == ProcessOutcome.SKIPPED
    assert provider.sent == []
    assert stored(uow).status.value == "cancelled"


async def test_already_sent_notification_is_not_sent_twice(uow, retry_queue):
    provider = FakeProvider()
    notification = await store(uow, make_queued())
    use_case = make_use_case(uow, provider, retry_queue)

    await use_case.execute(notification.id)
    duplicate = await use_case.execute(notification.id)

    assert duplicate == ProcessOutcome.SKIPPED
    assert len(provider.sent) == 1


async def test_pending_notification_is_skipped(uow, retry_queue):
    provider = FakeProvider()
    pending = Notification(
        recipient=Recipient(name="Maria", metadata={}),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá",
    )
    await store(uow, pending)

    outcome = await make_use_case(uow, provider, retry_queue).execute(pending.id)

    assert outcome == ProcessOutcome.SKIPPED
    assert provider.sent == []


async def test_unknown_notification_is_skipped(uow, retry_queue):
    outcome = await make_use_case(uow, FakeProvider(), retry_queue).execute(uuid.uuid4())

    assert outcome == ProcessOutcome.SKIPPED


async def test_failed_with_exhausted_attempts_is_skipped_not_retried(uow, retry_queue):
    provider = FakeProvider()
    notification = make_queued(max_attempts=1)
    notification.mark_as_processing()
    notification.mark_as_failed("já esgotada")
    await store(uow, notification)

    outcome = await make_use_case(uow, provider, retry_queue).execute(notification.id)

    assert outcome == ProcessOutcome.SKIPPED
    assert provider.sent == []
