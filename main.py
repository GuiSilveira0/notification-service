from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from api.routers import health, notification, template
from infrastructure.config import get_environment_variable
from infrastructure.logging_config import configure_logging
from infrastructure.messaging.in_memory_queue import InMemoryNotificationQueue
from infrastructure.messaging.rabbitmq import RabbitMQMessaging
from infrastructure.persistence.database import engine

log = structlog.get_logger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_environment_variable()
    configure_logging(settings.LOG_LEVEL)

    app.state.messaging = None
    if settings.QUEUE_BACKEND == "rabbitmq":
        messaging = RabbitMQMessaging(settings.RABBITMQ_URL)
        await messaging.connect()
        app.state.messaging = messaging
        app.state.queue = messaging
    else:
        log.warning("in_memory_queue", detail="QUEUE_BACKEND=memory: nenhum worker consome as mensagens")
        app.state.queue = InMemoryNotificationQueue()

    log.info("api_started", queue_backend=settings.QUEUE_BACKEND)
    try:
        yield
    finally:
        if app.state.messaging is not None:
            await app.state.messaging.close()
        await engine.dispose()
        log.info("api_stopped")


app = FastAPI(
    title="Notification Service",
    description="Serviço de notificações multicanal com DDD",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(notification.router)
app.include_router(template.router)
