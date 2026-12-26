import httpx
import pytest

from api.dependencies import get_unit_of_work
from main import app
from tests.application.fakes import FakeNotificationQueue, FakeUnitOfWork


@pytest.fixture
async def wired_client():
    uow = FakeUnitOfWork()
    queue = FakeNotificationQueue()
    app.state.queue = queue
    app.dependency_overrides[get_unit_of_work] = lambda: uow
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, uow, queue
    app.dependency_overrides.clear()
    del app.state.queue


async def test_send_get_cancel_and_retry_work_through_the_real_dependency_chain(wired_client):
    client, uow, queue = wired_client

    created = await client.post(
        "/api/v1/notifications",
        json={"recipient_name": "Maria", "channel": "email", "email": "m@exemplo.com", "content": "Oi"},
    )
    assert created.status_code == 202
    notification_id = created.json()["id"]
    assert len(queue.published) == 1

    assert (await client.get(f"/api/v1/notifications/{notification_id}")).status_code == 200
    assert (await client.post(f"/api/v1/notifications/{notification_id}/cancel")).status_code == 200
    assert (await client.post(f"/api/v1/notifications/{notification_id}/retry")).status_code == 409


async def test_templates_work_through_the_real_dependency_chain(wired_client):
    client, uow, queue = wired_client

    template = await client.post(
        "/api/v1/templates",
        json={"name": "boas-vindas", "channel": "email", "body_template": "Olá {{ nome }}"},
    )
    assert template.status_code == 201

    sent = await client.post(
        "/api/v1/notifications",
        json={
            "recipient_name": "Maria",
            "channel": "email",
            "email": "m@exemplo.com",
            "template_id": template.json()["id"],
            "template_variables": {"nome": "Maria"},
        },
    )
    assert sent.status_code == 202
    assert uow.committed_notifications[0].content == "Olá Maria"
    assert len(queue.published) == 1


async def test_queue_comes_from_app_state(wired_client):
    client, uow, queue = wired_client

    await client.post(
        "/api/v1/notifications",
        json={"recipient_name": "Maria", "channel": "email", "email": "m@exemplo.com", "content": "Oi"},
    )

    assert queue.published[0].id == uow.committed_notifications[0].id
