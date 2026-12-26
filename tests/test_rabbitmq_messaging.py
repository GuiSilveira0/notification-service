import asyncio
import json
import uuid

import pytest
import pytest_asyncio

from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority
from infrastructure.config import get_environment_variable
from infrastructure.messaging.rabbitmq import RabbitMQMessaging, parse_notification_id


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


def make_notification(channel=Channel.EMAIL, priority=Priority.NORMAL) -> Notification:
    return Notification(
        recipient=Recipient(name="Maria", metadata={}),
        channel=channel,
        priority=priority,
        content="Olá",
    )


async def next_message(queue, timeout: float = 5.0):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        message = await queue.get(fail=False)
        if message is not None:
            return message
        await asyncio.sleep(0.1)
    return None


async def test_publish_delivers_only_the_id_to_the_channel_queue(messaging):
    notification = make_notification(Channel.EMAIL)

    await messaging.publish(notification)

    message = await next_message(await messaging.get_work_queue(Channel.EMAIL))
    assert message is not None
    assert json.loads(message.body) == {"notification_id": str(notification.id)}
    assert parse_notification_id(message.body) == notification.id
    assert message.delivery_mode.name == "PERSISTENT"
    await message.ack()


async def test_publish_routes_by_channel(messaging):
    await messaging.publish(make_notification(Channel.WEBHOOK))

    assert await next_message(await messaging.get_work_queue(Channel.EMAIL), timeout=0.5) is None
    message = await next_message(await messaging.get_work_queue(Channel.WEBHOOK))
    assert message is not None
    await message.ack()


async def test_publish_sets_priority_from_notification(messaging):
    await messaging.publish(make_notification(priority=Priority.CRITICAL))

    message = await next_message(await messaging.get_work_queue(Channel.EMAIL))
    assert message.priority == 10
    await message.ack()


async def test_higher_priority_is_delivered_first(messaging):
    low = make_notification(priority=Priority.LOW)
    critical = make_notification(priority=Priority.CRITICAL)
    await messaging.publish(low)
    await messaging.publish(critical)

    queue = await messaging.get_work_queue(Channel.EMAIL)
    first = await next_message(queue)
    second = await next_message(queue)

    assert parse_notification_id(first.body) == critical.id
    assert parse_notification_id(second.body) == low.id
    await first.ack()
    await second.ack()


async def test_schedule_retry_redelivers_to_the_channel_queue_after_the_delay(messaging):
    notification = make_notification()
    loop = asyncio.get_running_loop()
    queue = await messaging.get_work_queue(Channel.EMAIL)

    started = loop.time()
    await messaging.schedule_retry(notification, delay_seconds=1)

    assert await queue.get(fail=False) is None, "a mensagem não pode chegar antes do atraso"
    message = await next_message(queue, timeout=5)
    elapsed = loop.time() - started

    assert message is not None
    assert parse_notification_id(message.body) == notification.id
    assert elapsed >= 0.9
    await message.ack()


async def test_retry_queues_with_different_delays_do_not_block_each_other(messaging):
    slow = make_notification()
    fast = make_notification()
    queue = await messaging.get_work_queue(Channel.EMAIL)

    await messaging.schedule_retry(slow, delay_seconds=8)
    await messaging.schedule_retry(fast, delay_seconds=1)

    first = await next_message(queue, timeout=5)
    assert first is not None
    assert parse_notification_id(first.body) == fast.id
    await first.ack()


async def test_dead_letter_stores_message_with_reason(messaging):
    notification = make_notification(Channel.WEBHOOK)

    await messaging.dead_letter(notification, "webhook respondeu 500")

    message = await next_message(await messaging.get_dead_letter_queue())
    assert message is not None
    assert parse_notification_id(message.body) == notification.id
    assert message.headers["x-failure-reason"] == "webhook respondeu 500"
    assert message.headers["x-channel"] == "webhook"
    await message.ack()


async def test_rejected_message_goes_to_the_dead_letter_queue(messaging):
    notification = make_notification()
    await messaging.publish(notification)
    message = await next_message(await messaging.get_work_queue(Channel.EMAIL))

    await message.reject(requeue=False)

    dead = await next_message(await messaging.get_dead_letter_queue())
    assert dead is not None
    assert parse_notification_id(dead.body) == notification.id
    await dead.ack()


async def test_is_connected_reflects_the_connection_state(messaging):
    assert messaging.is_connected is True


def test_parse_notification_id_rejects_malformed_bodies():
    for body in (b"nao e json", b"{}", b'{"notification_id": "nao-e-uuid"}', b"[]"):
        with pytest.raises(ValueError):
            parse_notification_id(body)
