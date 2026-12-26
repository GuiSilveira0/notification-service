from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority


@dataclass(frozen=True, kw_only=True)
class SendNotificationCommand:
    recipient_name: str
    channel: Channel
    email: str | None = None
    webhook_url: str | None = None
    content: str | None = None
    subject: str | None = None
    template_id: UUID | None = None
    template_variables: dict = field(default_factory=dict)
    priority: Priority = Priority.NORMAL
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if (self.content is None) == (self.template_id is None):
            raise ValueError("Informe content ou template_id, mas não os dois")
        if self.channel == Channel.EMAIL and self.email is None:
            raise ValueError("email é obrigatório para o canal EMAIL")
        if self.channel == Channel.WEBHOOK and self.webhook_url is None:
            raise ValueError("webhook_url é obrigatório para o canal WEBHOOK")


@dataclass(frozen=True, kw_only=True)
class NotificationResponse:
    id: UUID
    status: str
    channel: str
    created_at: datetime
