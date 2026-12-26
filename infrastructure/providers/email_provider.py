from email.message import EmailMessage

import aiosmtplib

from application.exceptions import DeliveryError
from application.ports.notification_provider import NotificationProvider
from domain.entities.notification import Notification
from domain.value_objects.channel import Channel


class EmailProvider(NotificationProvider):

    channel = Channel.EMAIL

    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        username: str | None = None,
        password: str | None = None,
        start_tls: bool = False,
        timeout_seconds: float = 10.0,
    ):
        self._host = host
        self._port = port
        self._sender = sender
        self._username = username or None
        self._password = password or None
        self._start_tls = start_tls
        self._timeout = timeout_seconds

    async def send(self, notification: Notification) -> None:
        recipient = notification.recipient
        if recipient.email is None:
            raise DeliveryError("O destinatário não tem email")

        try:
            message = EmailMessage()
            message["From"] = self._sender
            message["To"] = str(recipient.email)
            message["Subject"] = notification.subject or "(sem assunto)"
            message.set_content(notification.content)
        except ValueError as error:
            raise DeliveryError(f"Mensagem de email inválida: {error}") from error

        try:
            await aiosmtplib.send(
                message,
                hostname=self._host,
                port=self._port,
                username=self._username,
                password=self._password,
                start_tls=self._start_tls,
                timeout=self._timeout,
            )
        except (aiosmtplib.SMTPException, OSError) as error:
            raise DeliveryError(f"Falha ao enviar email: {error!r}") from error
