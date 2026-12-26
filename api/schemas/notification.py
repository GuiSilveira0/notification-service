from dataclasses import asdict
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

from application.dto.get_notification import NotificationDetails
from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority


class SendNotificationRequest(BaseModel):
    recipient_name: str = Field(min_length=1)
    channel: Channel
    email: str | None = None
    webhook_url: str | None = None

    content: str | None = None
    subject: str | None = None
    template_id: UUID | None = None
    template_variables: dict = Field(default_factory=dict)

    priority: Priority = Priority.NORMAL
    metadata: dict = Field(default_factory=dict)


class NotificationResponseSchema(BaseModel):
    id: UUID
    status: str
    channel: str
    created_at: AwareDatetime


class NotificationDetailsSchema(BaseModel):
    id: UUID
    status: str
    channel: str
    priority: str
    recipient_name: str
    subject: str | None
    content: str
    attempts: int
    max_attempts: int
    sent_at: AwareDatetime | None
    failed_at: AwareDatetime | None
    failure_reason: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @classmethod
    def from_details(cls, details: NotificationDetails) -> "NotificationDetailsSchema":
        return cls(**asdict(details))
