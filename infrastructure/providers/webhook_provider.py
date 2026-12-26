from urllib.parse import urlparse

import httpx

from application.exceptions import DeliveryError
from application.ports.notification_provider import NotificationProvider
from domain.entities.notification import Notification
from domain.value_objects.channel import Channel


class WebhookProvider(NotificationProvider):

    channel = Channel.WEBHOOK

    def __init__(self, timeout_seconds: float = 10.0, client: httpx.AsyncClient | None = None):
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)

    async def send(self, notification: Notification) -> None:
        url = notification.recipient.webhook_url
        if not url:
            raise DeliveryError("O destinatário não tem webhook_url")
        if urlparse(url).scheme not in ("http", "https"):
            raise DeliveryError(f"webhook_url inválida (use http ou https): {url}")

        payload = {
            "notification_id": str(notification.id),
            "subject": notification.subject,
            "content": notification.content,
            "priority": notification.priority.value,
            "metadata": notification.metadata,
        }

        try:
            response = await self._client.post(url, json=payload)
        except httpx.HTTPError as error:
            raise DeliveryError(f"Falha de rede ao chamar o webhook: {error!r}") from error

        if not response.is_success:
            raise DeliveryError(f"O webhook respondeu com status {response.status_code}")

    async def aclose(self) -> None:
        await self._client.aclose()
