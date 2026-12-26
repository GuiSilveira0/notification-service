import uuid
from dataclasses import FrozenInstanceError

import pytest

from application.dto.send_notification import SendNotificationCommand
from domain.value_objects.channel import Channel


def make_command(**overrides) -> SendNotificationCommand:
    data = {
        "recipient_name": "Maria",
        "channel": Channel.EMAIL,
        "email": "maria@exemplo.com",
        "content": "Olá, Maria!",
    }
    data.update(overrides)
    return SendNotificationCommand(**data)


def test_valid_email_command_with_content():
    command = make_command()

    assert command.channel == Channel.EMAIL
    assert command.email == "maria@exemplo.com"
    assert command.content == "Olá, Maria!"


def test_valid_command_with_template_id():
    template_id = uuid.uuid4()

    command = make_command(content=None, template_id=template_id)

    assert command.template_id == template_id
    assert command.content is None


def test_content_and_template_id_together_raise():
    with pytest.raises(ValueError):
        make_command(template_id=uuid.uuid4())


def test_neither_content_nor_template_id_raise():
    with pytest.raises(ValueError):
        make_command(content=None, template_id=None)


@pytest.mark.parametrize(
    "channel, missing_field",
    [
        (Channel.EMAIL, "email"),
        (Channel.WEBHOOK, "webhook_url"),
    ],
)
def test_channel_without_required_contact_raises(channel, missing_field):
    contacts = {"email": None, "webhook_url": None}

    with pytest.raises(ValueError, match=missing_field):
        make_command(channel=channel, **contacts)


@pytest.mark.parametrize(
    "channel, contacts",
    [
        (Channel.WEBHOOK, {"email": None, "webhook_url": "https://exemplo.com/hook"}),
    ],
)
def test_channel_with_its_required_contact_is_valid(channel, contacts):
    command = make_command(channel=channel, **contacts)

    assert command.channel == channel


def test_command_is_immutable():
    command = make_command()

    with pytest.raises(FrozenInstanceError):
        command.email = "outro@exemplo.com"
