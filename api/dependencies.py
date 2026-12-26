from functools import lru_cache

from fastapi import Depends, Request

from application.ports.notification_queue import NotificationQueue
from application.ports.template_renderer import TemplateRenderer
from application.ports.unit_of_work import UnitOfWork
from application.usecases.cancel_notification import CancelNotificationUseCase
from application.usecases.get_notification import GetNotificationUseCase
from application.usecases.retry_notification import RetryNotificationUseCase
from application.usecases.send_notification import SendNotificationUseCase
from application.usecases.templates import (
    CreateTemplateUseCase,
    DeleteTemplateUseCase,
    GetTemplateUseCase,
    ListTemplatesUseCase,
    UpdateTemplateUseCase,
)
from infrastructure.config import get_environment_variable
from infrastructure.persistence.database import async_session
from infrastructure.persistence.sql_unit_of_work import SqlUnitOfWork
from infrastructure.templates.jinja_renderer import JinjaTemplateRenderer


def get_unit_of_work() -> UnitOfWork:
    return SqlUnitOfWork(async_session)


@lru_cache
def get_template_renderer() -> TemplateRenderer:
    return JinjaTemplateRenderer()


def get_notification_queue(request: Request) -> NotificationQueue:
    return request.app.state.queue


def get_send_notification_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
    queue: NotificationQueue = Depends(get_notification_queue),
    renderer: TemplateRenderer = Depends(get_template_renderer),
) -> SendNotificationUseCase:
    return SendNotificationUseCase(
        uow=uow,
        queue=queue,
        renderer=renderer,
        max_attempts=get_environment_variable().MAX_RETRY_ATTEMPTS,
    )


def get_get_notification_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
) -> GetNotificationUseCase:
    return GetNotificationUseCase(uow=uow)


def get_cancel_notification_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
) -> CancelNotificationUseCase:
    return CancelNotificationUseCase(uow=uow)


def get_retry_notification_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
    queue: NotificationQueue = Depends(get_notification_queue),
) -> RetryNotificationUseCase:
    return RetryNotificationUseCase(uow=uow, queue=queue)


def get_create_template_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
    renderer: TemplateRenderer = Depends(get_template_renderer),
) -> CreateTemplateUseCase:
    return CreateTemplateUseCase(uow=uow, renderer=renderer)


def get_get_template_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
) -> GetTemplateUseCase:
    return GetTemplateUseCase(uow=uow)


def get_list_templates_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
) -> ListTemplatesUseCase:
    return ListTemplatesUseCase(uow=uow)


def get_update_template_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
    renderer: TemplateRenderer = Depends(get_template_renderer),
) -> UpdateTemplateUseCase:
    return UpdateTemplateUseCase(uow=uow, renderer=renderer)


def get_delete_template_use_case(
    uow: UnitOfWork = Depends(get_unit_of_work),
) -> DeleteTemplateUseCase:
    return DeleteTemplateUseCase(uow=uow)
