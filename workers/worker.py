import argparse
import asyncio

import structlog
from aio_pika.abc import AbstractIncomingMessage

from application.usecases.process_notification import ProcessNotificationUseCase
from domain.value_objects.channel import Channel
from infrastructure.config import get_environment_variable
from infrastructure.logging_config import configure_logging
from infrastructure.messaging.rabbitmq import RabbitMQMessaging, parse_notification_id
from infrastructure.persistence.database import async_session, engine
from infrastructure.persistence.sql_unit_of_work import SqlUnitOfWork
from infrastructure.providers.email_provider import EmailProvider
from infrastructure.providers.webhook_provider import WebhookProvider

REQUEUE_DELAY_SECONDS = 2
PREFETCH = 10

log = structlog.get_logger("worker")


async def handle_message(message: AbstractIncomingMessage, use_case: ProcessNotificationUseCase) -> None:
    try:
        notification_id = parse_notification_id(message.body)
    except ValueError as error:
        log.error("invalid_message", error=str(error))
        await message.reject(requeue=False)
        return

    try:
        outcome = await use_case.execute(notification_id)
    except Exception:
        log.exception("processing_error", notification_id=str(notification_id))
        await asyncio.sleep(REQUEUE_DELAY_SECONDS)
        await message.nack(requeue=True)
        return

    log.info("notification_processed", notification_id=str(notification_id), outcome=outcome.value)
    await message.ack()


async def run(channel: Channel) -> None:
    settings = get_environment_variable()
    configure_logging(settings.LOG_LEVEL)

    if channel == Channel.WEBHOOK:
        provider = WebhookProvider(timeout_seconds=settings.WEBHOOK_TIMEOUT_SECONDS)
    else:
        provider = EmailProvider(
            host=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            sender=settings.SMTP_FROM,
            username=settings.SMTP_USER,
            password=settings.SMTP_PASSWORD,
            start_tls=settings.SMTP_START_TLS,
        )

    messaging = RabbitMQMessaging(settings.RABBITMQ_URL)
    await messaging.connect()
    await messaging.set_prefetch(PREFETCH)

    use_case = ProcessNotificationUseCase(
        uow=SqlUnitOfWork(async_session),
        providers={channel: provider},
        retry_queue=messaging,
        backoff_base=settings.RETRY_BACKOFF_BASE,
        initial_delay=settings.RETRY_INITIAL_DELAY,
    )

    queue = await messaging.get_work_queue(channel)
    log.info("worker_started", channel=channel.value)
    try:
        async with queue.iterator() as messages:
            async for message in messages:
                await handle_message(message, use_case)
    finally:
        log.info("worker_stopping", channel=channel.value)
        if hasattr(provider, "aclose"):
            await provider.aclose()
        await messaging.close()
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Worker de notificações")
    parser.add_argument("channel", choices=[c.value for c in Channel])
    args = parser.parse_args()

    try:
        asyncio.run(run(Channel(args.channel)))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
