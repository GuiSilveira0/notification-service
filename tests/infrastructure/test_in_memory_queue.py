from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority
from infrastructure.messaging.in_memory_queue import InMemoryNotificationQueue


def make_notification() -> Notification:
    return Notification(
        recipient=Recipient(name="Maria", metadata={}),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá",
    )


async def test_publish_adds_to_the_queue():
    queue = InMemoryNotificationQueue()
    assert queue.size == 0

    await queue.publish(make_notification())
    await queue.publish(make_notification())

    assert queue.size == 2
