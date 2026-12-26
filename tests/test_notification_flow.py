import asyncio
import uuid

import pytest
import pytest_asyncio

from application.dto.send_notification import SendNotificationCommand
from application.exceptions import DeliveryError
from application.usecases.get_notification import GetNotificationUseCase
from application.usecases.process_notification import ProcessNotificationUseCase, ProcessOutcome
from application.usecases.send_notification import SendNotificationUseCase
from domain.value_objects.channel import Channel
from infrastructure.config import get_environment_variable
from infrastructure.messaging.rabbitmq import RabbitMQMessaging, parse_notification_id
from infrastructure.persistence.sql_unit_of_work import SqlUnitOfWork
from infrastructure.templates.jinja_renderer import JinjaTemplateRenderer
from tests.application.fakes import FakeProvider


@pytest_asyncio.fixture
async def messaging():
    broker = RabbitMQMessaging(
        get_environment_variable().RABBITMQ_URL, prefix=f"test-{uuid.uuid4().hex[:8]}"
    )
    try:
        await asyncio.wait_for(broker.connect(), timeout=5)
    except Exception:
        pytest.skip("RabbitMQ indisponível (docker-compose up -d)")
    yield broker
    await broker.delete_topology()
    await broker.close()


async def next_message(queue, timeout: float = 6.0):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        message = await queue.get(fail=False)
        if message is not None:
            return message
        await asyncio.sleep(0.1)
    return None


async def send(session_factory, messaging, created_ids, max_attempts: int):
    use_case = SendNotificationUseCase(
        SqlUnitOfWork(session_factory), messaging, JinjaTemplateRenderer(), max_attempts=max_attempts
    )
    response = await use_case.execute(
        SendNotificationCommand(
            recipient_name="Maria",
            channel=Channel.EMAIL,
            email="maria@exemplo.com",
            content="Olá",
        )
    )
    created_ids.append(response.id)
    return response.id


def worker_use_case(session_factory, messaging, provider):
    return ProcessNotificationUseCase(
        uow=SqlUnitOfWork(session_factory),
        providers={Channel.EMAIL: provider},
        retry_queue=messaging,
        backoff_base=2,
        initial_delay=1,
    )


async def consume_and_process(messaging, use_case) -> ProcessOutcome:
    queue = await messaging.get_work_queue(Channel.EMAIL)
    message = await next_message(queue)
    assert message is not None, "nenhuma mensagem chegou à fila do canal"
    outcome = await use_case.execute(parse_notification_id(message.body))
    await message.ack()
    return outcome


async def details(session_factory, notification_id):
    return await GetNotificationUseCase(SqlUnitOfWork(session_factory)).execute(notification_id)


async def test_delivery_succeeds_on_first_attempt(session_factory, messaging, created_ids):
    provider = FakeProvider()
    notification_id = await send(session_factory, messaging, created_ids, max_attempts=3)
    assert (await details(session_factory, notification_id)).status == "queued"

    outcome = await consume_and_process(messaging, worker_use_case(session_factory, messaging, provider))

    assert outcome == ProcessOutcome.SENT
    result = await details(session_factory, notification_id)
    assert result.status == "sent"
    assert result.attempts == 1
    assert result.sent_at is not None
    assert len(provider.sent) == 1


async def test_failure_is_retried_after_the_backoff_and_then_succeeds(
    session_factory, messaging, created_ids
):
    provider = FakeProvider(failures=[DeliveryError("smtp fora do ar")])
    use_case = worker_use_case(session_factory, messaging, provider)
    notification_id = await send(session_factory, messaging, created_ids, max_attempts=3)

    first = await consume_and_process(messaging, use_case)

    assert first == ProcessOutcome.RETRY_SCHEDULED
    failed = await details(session_factory, notification_id)
    assert failed.status == "failed"
    assert failed.failure_reason == "smtp fora do ar"
    assert failed.attempts == 1

    second = await consume_and_process(messaging, use_case)

    assert second == ProcessOutcome.SENT
    final = await details(session_factory, notification_id)
    assert final.status == "sent"
    assert final.attempts == 2
    assert final.failure_reason is None


async def test_exhausted_retries_end_in_the_dead_letter_queue(session_factory, messaging, created_ids):
    provider = FakeProvider(failures=[DeliveryError("erro 1"), DeliveryError("erro 2")])
    use_case = worker_use_case(session_factory, messaging, provider)
    notification_id = await send(session_factory, messaging, created_ids, max_attempts=2)

    first = await consume_and_process(messaging, use_case)
    second = await consume_and_process(messaging, use_case)

    assert (first, second) == (ProcessOutcome.RETRY_SCHEDULED, ProcessOutcome.DEAD_LETTERED)
    result = await details(session_factory, notification_id)
    assert result.status == "failed"
    assert result.attempts == 2
    assert result.failure_reason == "erro 2"

    dead = await next_message(await messaging.get_dead_letter_queue())
    assert dead is not None
    assert parse_notification_id(dead.body) == notification_id
    assert dead.headers["x-failure-reason"] == "erro 2"
    await dead.ack()
    assert provider.sent == []


async def test_cancelled_notification_is_not_sent_when_its_message_arrives(
    session_factory, messaging, created_ids
):
    from application.usecases.cancel_notification import CancelNotificationUseCase

    provider = FakeProvider()
    notification_id = await send(session_factory, messaging, created_ids, max_attempts=3)
    await CancelNotificationUseCase(SqlUnitOfWork(session_factory)).execute(notification_id)

    outcome = await consume_and_process(messaging, worker_use_case(session_factory, messaging, provider))

    assert outcome == ProcessOutcome.SKIPPED
    assert provider.sent == []
    assert (await details(session_factory, notification_id)).status == "cancelled"
