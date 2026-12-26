import json
from uuid import UUID

import aio_pika
from aio_pika.abc import AbstractRobustChannel, AbstractRobustConnection, AbstractRobustQueue

from application.ports.notification_queue import NotificationQueue
from application.ports.retry_queue import RetryQueue
from domain.entities.notification import Notification
from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority

DEFAULT_PREFIX = "notifications"

_PRIORITY = {Priority.LOW: 1, Priority.NORMAL: 4, Priority.HIGH: 7, Priority.CRITICAL: 10}
_MAX_PRIORITY = 10


def work_queue_name(channel: Channel, prefix: str = DEFAULT_PREFIX) -> str:
    return f"{prefix}.{channel.value}"


def retry_queue_name(channel: Channel, delay_seconds: int, prefix: str = DEFAULT_PREFIX) -> str:
    return f"{prefix}.{channel.value}.retry.{delay_seconds}s"


def parse_notification_id(body: bytes) -> UUID:
    try:
        return UUID(json.loads(body)["notification_id"])
    except (KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"Mensagem inválida: {error!r}") from error


def _body(notification: Notification, **extra) -> bytes:
    return json.dumps({"notification_id": str(notification.id), **extra}).encode()


class RabbitMQMessaging(NotificationQueue, RetryQueue):
    def __init__(self, url: str, prefix: str = DEFAULT_PREFIX):
        self._url = url
        self._prefix = prefix
        self._exchange_name = prefix
        self._retry_exchange_name = f"{prefix}.retry"
        self._dead_letter_exchange_name = f"{prefix}.dlx"
        self.dead_letter_queue_name = f"{prefix}.dlq"
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractRobustChannel | None = None
        self._exchange: aio_pika.abc.AbstractExchange | None = None
        self._retry_exchange: aio_pika.abc.AbstractExchange | None = None
        self._dead_letter_exchange: aio_pika.abc.AbstractExchange | None = None
        self._declared_retry_queues: set[str] = set()

    async def connect(self) -> None:
        self._connection = await aio_pika.connect_robust(self._url)
        self._channel = await self._connection.channel()
        await self._declare_topology()

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None
            self._channel = None

    @property
    def is_connected(self) -> bool:
        return (
            self._connection is not None
            and not self._connection.is_closed
            and self._channel is not None
            and not self._channel.is_closed
        )

    async def set_prefetch(self, count: int) -> None:
        await self._require_channel().set_qos(prefetch_count=count)

    async def get_dead_letter_queue(self) -> AbstractRobustQueue:
        return await self._require_channel().get_queue(self.dead_letter_queue_name)

    async def get_work_queue(self, channel: Channel) -> AbstractRobustQueue:
        return await self._require_channel().get_queue(work_queue_name(channel, self._prefix))

    async def delete_topology(self) -> None:
        channel = self._require_channel()
        queues = [self.dead_letter_queue_name]
        queues += [work_queue_name(c, self._prefix) for c in Channel]
        queues += list(self._declared_retry_queues)
        for name in queues:
            await channel.queue_delete(name)
        for name in (self._exchange_name, self._retry_exchange_name, self._dead_letter_exchange_name):
            await channel.exchange_delete(name)
        self._declared_retry_queues.clear()


    async def publish(self, notification: Notification) -> None:
        self._require_channel()
        message = aio_pika.Message(
            body=_body(notification),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            priority=_PRIORITY[notification.priority],
        )
        await self._exchange.publish(message, routing_key=notification.channel.value)


    async def schedule_retry(self, notification: Notification, delay_seconds: int) -> None:
        self._require_channel()
        await self._ensure_retry_queue(notification.channel, delay_seconds)
        message = aio_pika.Message(
            body=_body(notification),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            priority=_PRIORITY[notification.priority],
        )
        await self._retry_exchange.publish(
            message, routing_key=f"{notification.channel.value}.{delay_seconds}"
        )

    async def dead_letter(self, notification: Notification, reason: str) -> None:
        self._require_channel()
        message = aio_pika.Message(
            body=_body(notification, reason=reason[:500]),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            headers={"x-channel": notification.channel.value, "x-failure-reason": reason[:500]},
        )
        await self._dead_letter_exchange.publish(message, routing_key="")


    def _require_channel(self) -> AbstractRobustChannel:
        if self._channel is None:
            raise RuntimeError("RabbitMQMessaging não está conectado; chame connect() antes")
        return self._channel

    async def _declare_topology(self) -> None:
        channel = self._require_channel()
        self._exchange = await channel.declare_exchange(
            self._exchange_name, aio_pika.ExchangeType.DIRECT, durable=True
        )
        self._retry_exchange = await channel.declare_exchange(
            self._retry_exchange_name, aio_pika.ExchangeType.DIRECT, durable=True
        )
        self._dead_letter_exchange = await channel.declare_exchange(
            self._dead_letter_exchange_name, aio_pika.ExchangeType.FANOUT, durable=True
        )

        dead_letter_queue = await channel.declare_queue(self.dead_letter_queue_name, durable=True)
        await dead_letter_queue.bind(self._dead_letter_exchange)

        for notification_channel in Channel:
            queue = await channel.declare_queue(
                work_queue_name(notification_channel, self._prefix),
                durable=True,
                arguments={
                    "x-max-priority": _MAX_PRIORITY,
                    "x-dead-letter-exchange": self._dead_letter_exchange_name,
                },
            )
            await queue.bind(self._exchange, routing_key=notification_channel.value)

    async def _ensure_retry_queue(self, notification_channel: Channel, delay_seconds: int) -> None:
        name = retry_queue_name(notification_channel, delay_seconds, self._prefix)
        if name in self._declared_retry_queues:
            return

        queue = await self._require_channel().declare_queue(
            name,
            durable=True,
            arguments={
                "x-message-ttl": delay_seconds * 1000,
                "x-max-priority": _MAX_PRIORITY,
                "x-dead-letter-exchange": self._exchange_name,
                "x-dead-letter-routing-key": notification_channel.value,
            },
        )
        await queue.bind(
            self._retry_exchange, routing_key=f"{notification_channel.value}.{delay_seconds}"
        )
        self._declared_retry_queues.add(name)
