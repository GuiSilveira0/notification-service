import httpx
import pytest

from api import dependencies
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
from infrastructure.templates.jinja_renderer import JinjaTemplateRenderer
from main import app
from tests.application.fakes import FakeNotificationQueue, FakeUnitOfWork


@pytest.fixture
def uow():
    return FakeUnitOfWork()


@pytest.fixture
def queue():
    return FakeNotificationQueue()


@pytest.fixture
async def client(uow, queue):
    renderer = JinjaTemplateRenderer()
    overrides = {
        dependencies.get_send_notification_use_case: lambda: SendNotificationUseCase(uow, queue, renderer),
        dependencies.get_get_notification_use_case: lambda: GetNotificationUseCase(uow),
        dependencies.get_cancel_notification_use_case: lambda: CancelNotificationUseCase(uow),
        dependencies.get_retry_notification_use_case: lambda: RetryNotificationUseCase(uow, queue),
        dependencies.get_create_template_use_case: lambda: CreateTemplateUseCase(uow, renderer),
        dependencies.get_get_template_use_case: lambda: GetTemplateUseCase(uow),
        dependencies.get_list_templates_use_case: lambda: ListTemplatesUseCase(uow),
        dependencies.get_update_template_use_case: lambda: UpdateTemplateUseCase(uow, renderer),
        dependencies.get_delete_template_use_case: lambda: DeleteTemplateUseCase(uow),
    }
    app.dependency_overrides.update(overrides)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()
