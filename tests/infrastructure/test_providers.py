import json

import aiosmtplib
import httpx
import pytest

from application.exceptions import DeliveryError
from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.channel import Channel
from domain.value_objects.email_address import EmailAddress
from domain.value_objects.priority import Priority
from infrastructure.providers.email_provider import EmailProvider
from infrastructure.providers.webhook_provider import WebhookProvider


def make_notification(channel=Channel.WEBHOOK, **recipient_fields) -> Notification:
    return Notification(
        recipient=Recipient(name="Maria", metadata={}, **recipient_fields),
        channel=channel,
        priority=Priority.HIGH,
        content="Olá, Maria!",
        subject="Assunto",
        metadata={"origem": "teste"},
    )


def webhook_provider(handler) -> WebhookProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return WebhookProvider(client=client)



async def test_webhook_posts_the_expected_payload():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(200)

    notification = make_notification(webhook_url="https://exemplo.com/hook")

    await webhook_provider(handler).send(notification)

    assert captured["url"] == "https://exemplo.com/hook"
    assert captured["body"] == {
        "notification_id": str(notification.id),
        "subject": "Assunto",
        "content": "Olá, Maria!",
        "priority": "high",
        "metadata": {"origem": "teste"},
    }


@pytest.mark.parametrize("status_code", [400, 404, 500, 503])
async def test_webhook_error_status_is_a_delivery_error(status_code):
    provider = webhook_provider(lambda request: httpx.Response(status_code))

    with pytest.raises(DeliveryError, match=str(status_code)):
        await provider.send(make_notification(webhook_url="https://exemplo.com/hook"))


async def test_webhook_network_error_is_a_delivery_error():
    def handler(request):
        raise httpx.ConnectError("sem rede")

    with pytest.raises(DeliveryError):
        await webhook_provider(handler).send(make_notification(webhook_url="https://exemplo.com"))


async def test_webhook_timeout_is_a_delivery_error():
    def handler(request):
        raise httpx.ReadTimeout("lento demais")

    with pytest.raises(DeliveryError):
        await webhook_provider(handler).send(make_notification(webhook_url="https://exemplo.com"))


async def test_webhook_without_url_is_a_delivery_error():
    with pytest.raises(DeliveryError):
        await webhook_provider(lambda r: httpx.Response(200)).send(make_notification())


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://exemplo.com/x", "gopher://x"])
async def test_webhook_rejects_non_http_schemes(url):
    called = []

    def handler(request):
        called.append(request)
        return httpx.Response(200)

    with pytest.raises(DeliveryError):
        await webhook_provider(handler).send(make_notification(webhook_url=url))

    assert called == []



def email_provider(**kwargs) -> EmailProvider:
    return EmailProvider(host="localhost", port=1025, sender="noreply@exemplo.com", **kwargs)


async def test_email_sends_message_with_expected_fields(monkeypatch):
    sent = {}

    async def fake_send(message, **kwargs):
        sent["message"] = message
        sent["kwargs"] = kwargs

    monkeypatch.setattr(aiosmtplib, "send", fake_send)
    notification = make_notification(
        channel=Channel.EMAIL, email=EmailAddress("maria@exemplo.com")
    )

    await email_provider().send(notification)

    message = sent["message"]
    assert message["From"] == "noreply@exemplo.com"
    assert message["To"] == "maria@exemplo.com"
    assert message["Subject"] == "Assunto"
    assert message.get_content().strip() == "Olá, Maria!"
    assert sent["kwargs"]["hostname"] == "localhost"
    assert sent["kwargs"]["port"] == 1025
    assert sent["kwargs"]["username"] is None
    assert sent["kwargs"]["start_tls"] is False


async def test_email_uses_credentials_when_configured(monkeypatch):
    sent = {}

    async def fake_send(message, **kwargs):
        sent.update(kwargs)

    monkeypatch.setattr(aiosmtplib, "send", fake_send)
    provider = email_provider(username="user", password="pass", start_tls=True)

    await provider.send(make_notification(channel=Channel.EMAIL, email=EmailAddress("a@b.com")))

    assert sent["username"] == "user"
    assert sent["password"] == "pass"
    assert sent["start_tls"] is True


@pytest.mark.parametrize("error", [aiosmtplib.SMTPException("smtp"), ConnectionRefusedError("recusado")])
async def test_email_smtp_and_network_errors_are_delivery_errors(monkeypatch, error):
    async def fake_send(message, **kwargs):
        raise error

    monkeypatch.setattr(aiosmtplib, "send", fake_send)

    with pytest.raises(DeliveryError):
        await email_provider().send(
            make_notification(channel=Channel.EMAIL, email=EmailAddress("a@b.com"))
        )


async def test_email_without_address_is_a_delivery_error():
    with pytest.raises(DeliveryError):
        await email_provider().send(make_notification(channel=Channel.EMAIL))


async def test_email_subject_with_line_break_is_rejected(monkeypatch):
    called = []

    async def fake_send(message, **kwargs):
        called.append(message)

    monkeypatch.setattr(aiosmtplib, "send", fake_send)
    notification = make_notification(channel=Channel.EMAIL, email=EmailAddress("a@b.com"))
    notification.subject = "Oi\r\nBcc: alguem@exemplo.com"

    with pytest.raises(DeliveryError):
        await email_provider().send(notification)

    assert called == []
