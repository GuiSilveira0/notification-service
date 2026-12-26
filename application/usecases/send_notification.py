from application.dto.send_notification import NotificationResponse, SendNotificationCommand
from application.exceptions import TemplateNotFound
from application.ports.notification_queue import NotificationQueue
from application.ports.template_renderer import TemplateRenderer
from application.ports.unit_of_work import UnitOfWork
from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.email_address import EmailAddress


class SendNotificationUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        queue: NotificationQueue,
        renderer: TemplateRenderer,
        max_attempts: int = 3,
    ):
        self._uow = uow
        self._queue = queue
        self._renderer = renderer
        self._max_attempts = max_attempts

    async def execute(self, command: SendNotificationCommand) -> NotificationResponse:
        email = EmailAddress(command.email) if command.email else None

        recipient = Recipient(
            name=command.recipient_name,
            email=email,
            webhook_url=command.webhook_url,
            metadata={},
        )

        async with self._uow:
            content, subject = await self._resolve_content(command)

            notification = Notification(
                recipient=recipient,
                channel=command.channel,
                priority=command.priority,
                content=content,
                subject=subject,
                template_id=command.template_id,
                metadata=command.metadata,
                max_attempts=self._max_attempts,
            )
            notification.mark_as_queued()

            await self._uow.notifications.save(notification)
            await self._uow.commit()

        await self._queue.publish(notification)

        return NotificationResponse(
            id=notification.id,
            status=notification.status.value,
            channel=notification.channel.value,
            created_at=notification.created_at,
        )

    async def _resolve_content(self, command: SendNotificationCommand) -> tuple[str, str | None]:
        if command.template_id is None:
            return command.content, command.subject

        template = await self._uow.templates.get_by_id(command.template_id)
        if template is None:
            raise TemplateNotFound(command.template_id)
        if template.channel != command.channel:
            raise ValueError(
                f"O template é do canal {template.channel.value}, "
                f"mas a notificação é do canal {command.channel.value}"
            )

        content = self._renderer.render(template.body_template, command.template_variables)

        subject = command.subject
        if subject is None and template.subject_template is not None:
            subject = self._renderer.render(template.subject_template, command.template_variables)

        return content, subject
