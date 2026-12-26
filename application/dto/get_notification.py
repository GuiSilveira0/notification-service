from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from domain.entities.notification import Notification


@dataclass(frozen=True, kw_only=True)
class NotificationDetails:
    id: UUID
    status: str
    channel: str
    priority: str
    recipient_name: str
    subject: str | None
    content: str
    attempts: int
    max_attempts: int
    sent_at: datetime | None
    failed_at: datetime | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, notification: Notification) -> "NotificationDetails":
        return cls(
            id=notification.id,
            status=notification.status.value,
            channel=notification.channel.value,
            priority=notification.priority.value,
            recipient_name=notification.recipient.name,
            subject=notification.subject,
            content=notification.content,
            attempts=notification.attempts,
            max_attempts=notification.max_attempts,
            sent_at=notification.sent_at,
            failed_at=notification.failed_at,
            failure_reason=notification.failure_reason,
            created_at=notification.created_at,
            updated_at=notification.updated_at,
        )
