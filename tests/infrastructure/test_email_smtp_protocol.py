import asyncio
from email import message_from_bytes
from email.policy import default

import pytest

from application.exceptions import DeliveryError
from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.channel import Channel
from domain.value_objects.email_address import EmailAddress
from domain.value_objects.priority import Priority
from infrastructure.providers.email_provider import EmailProvider


class MiniSmtpServer:

    def __init__(self):
        self.messages: list[dict] = []
        self._server: asyncio.AbstractServer | None = None
        self.port = 0

    async def start(self):
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self):
        self._server.close()
        await self._server.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        async def reply(line: str):
            writer.write(f"{line}\r\n".encode())
            await writer.drain()

        envelope = {"from": None, "to": []}
        await reply("220 mini-smtp ready")
        while line := await reader.readline():
            command = line.decode().strip()
            upper = command.upper()
            if upper.startswith("EHLO") or upper.startswith("HELO"):
                await reply("250 mini-smtp")
            elif upper.startswith("MAIL FROM"):
                envelope["from"] = command.split(":", 1)[1].strip(" <>")
                await reply("250 ok")
            elif upper.startswith("RCPT TO"):
                envelope["to"].append(command.split(":", 1)[1].strip(" <>"))
                await reply("250 ok")
            elif upper == "DATA":
                await reply("354 end with <CRLF>.<CRLF>")
                data = b""
                while True:
                    chunk = await reader.readline()
                    if chunk == b".\r\n":
                        break
                    data += chunk
                self.messages.append({**envelope, "raw": data})
                await reply("250 queued")
            elif upper == "QUIT":
                await reply("221 bye")
                break
            else:
                await reply("250 ok")
        writer.close()


@pytest.fixture
async def smtp():
    server = MiniSmtpServer()
    await server.start()
    yield server
    await server.stop()


def make_notification(**overrides) -> Notification:
    data = {
        "recipient": Recipient(name="Maria", metadata={}, email=EmailAddress("maria@exemplo.com")),
        "channel": Channel.EMAIL,
        "priority": Priority.NORMAL,
        "content": "Olá, Maria! Ação, coração.",
        "subject": "Bem-vinda à plataforma",
    }
    data.update(overrides)
    return Notification(**data)


async def test_email_is_delivered_over_smtp_with_utf8_content(smtp):
    provider = EmailProvider(host="127.0.0.1", port=smtp.port, sender="noreply@exemplo.com")

    await provider.send(make_notification())

    assert len(smtp.messages) == 1
    received = smtp.messages[0]
    assert received["from"] == "noreply@exemplo.com"
    assert received["to"] == ["maria@exemplo.com"]
    parsed = message_from_bytes(received["raw"], policy=default)
    assert parsed["Subject"] == "Bem-vinda à plataforma"
    assert parsed["To"] == "maria@exemplo.com"
    assert parsed.get_content().strip() == "Olá, Maria! Ação, coração."


async def test_connection_refused_is_a_delivery_error():
    provider = EmailProvider(host="127.0.0.1", port=1, sender="noreply@exemplo.com", timeout_seconds=2)

    with pytest.raises(DeliveryError):
        await provider.send(make_notification())
