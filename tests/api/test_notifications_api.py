import uuid

from domain.entities.notification import Notification
from domain.entities.recipient import Recipient
from domain.value_objects.channel import Channel
from domain.value_objects.priority import Priority

URL = "/api/v1/notifications"


def valid_body(**overrides) -> dict:
    body = {
        "recipient_name": "Maria",
        "channel": "email",
        "email": "maria@exemplo.com",
        "content": "Olá, Maria!",
    }
    body.update(overrides)
    return body


async def store(uow, notification: Notification) -> Notification:
    async with uow:
        await uow.notifications.save(notification)
        await uow.commit()
    return notification


def make_notification(max_attempts: int = 3) -> Notification:
    return Notification(
        recipient=Recipient(name="Maria", metadata={}),
        channel=Channel.EMAIL,
        priority=Priority.NORMAL,
        content="Olá",
        max_attempts=max_attempts,
    )


def make_failed(max_attempts: int = 3) -> Notification:
    notification = make_notification(max_attempts)
    notification.mark_as_queued()
    notification.mark_as_processing()
    notification.mark_as_failed("smtp fora do ar")
    return notification



async def test_post_returns_202_with_notification_data(client, uow, queue):
    response = await client.post(URL, json=valid_body())

    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "queued"
    assert data["channel"] == "email"
    assert data["id"] == str(uow.committed_notifications[0].id)
    assert len(queue.published) == 1


async def test_post_invalid_email_returns_422_and_saves_nothing(client, uow, queue):
    response = await client.post(URL, json=valid_body(email="abc"))

    assert response.status_code == 422
    assert uow.committed_notifications == []
    assert queue.published == []


async def test_post_channel_without_contact_returns_422(client):
    body = valid_body(channel="webhook")
    body.pop("email")

    response = await client.post(URL, json=body)

    assert response.status_code == 422


async def test_post_content_and_template_together_returns_422(client):
    response = await client.post(URL, json=valid_body(template_id=str(uuid.uuid4())))

    assert response.status_code == 422


async def test_post_unknown_channel_returns_422(client):
    response = await client.post(URL, json=valid_body(channel="pombo-correio"))

    assert response.status_code == 422


async def test_post_missing_required_field_returns_422(client):
    body = valid_body()
    body.pop("recipient_name")

    response = await client.post(URL, json=body)

    assert response.status_code == 422



async def create_template(client, **overrides) -> dict:
    body = {
        "name": f"boas-vindas-{uuid.uuid4()}",
        "channel": "email",
        "subject_template": "Bem-vindo, {{ nome }}",
        "body_template": "Olá {{ nome }}, seu plano é {{ plano }}.",
    }
    body.update(overrides)
    response = await client.post("/api/v1/templates", json=body)
    assert response.status_code == 201
    return response.json()


async def test_post_with_template_renders_content_and_subject(client, uow, queue):
    template = await create_template(client)
    body = valid_body(
        template_id=template["id"],
        template_variables={"nome": "Maria", "plano": "Pro"},
    )
    body.pop("content")

    response = await client.post(URL, json=body)

    assert response.status_code == 202
    saved = uow.committed_notifications[0]
    assert saved.content == "Olá Maria, seu plano é Pro."
    assert saved.subject == "Bem-vindo, Maria"
    assert str(saved.template_id) == template["id"]
    assert len(queue.published) == 1


async def test_post_with_template_explicit_subject_wins(client, uow):
    template = await create_template(client)
    body = valid_body(
        template_id=template["id"],
        template_variables={"nome": "Maria", "plano": "Pro"},
        subject="Assunto próprio",
    )
    body.pop("content")

    await client.post(URL, json=body)

    assert uow.committed_notifications[0].subject == "Assunto próprio"


async def test_post_with_template_missing_variable_returns_422(client, uow, queue):
    template = await create_template(client)
    body = valid_body(template_id=template["id"], template_variables={"nome": "Maria"})
    body.pop("content")

    response = await client.post(URL, json=body)

    assert response.status_code == 422
    assert uow.committed_notifications == []
    assert queue.published == []


async def test_post_with_unknown_template_returns_404(client):
    body = valid_body(template_id=str(uuid.uuid4()))
    body.pop("content")

    response = await client.post(URL, json=body)

    assert response.status_code == 404


async def test_post_with_template_of_another_channel_returns_422(client):
    template = await create_template(client, channel="webhook", subject_template=None)
    body = valid_body(template_id=template["id"], template_variables={"nome": "x", "plano": "y"})
    body.pop("content")

    response = await client.post(URL, json=body)

    assert response.status_code == 422



async def test_get_returns_200_with_full_details(client):
    created = await client.post(URL, json=valid_body(subject="Bem-vinda"))
    notification_id = created.json()["id"]

    response = await client.get(f"{URL}/{notification_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == notification_id
    assert data["status"] == "queued"
    assert data["channel"] == "email"
    assert data["priority"] == "normal"
    assert data["recipient_name"] == "Maria"
    assert data["subject"] == "Bem-vinda"
    assert data["content"] == "Olá, Maria!"
    assert data["attempts"] == 0
    assert data["sent_at"] is None
    assert "email" not in data


async def test_get_unknown_id_returns_404(client):
    response = await client.get(f"{URL}/{uuid.uuid4()}")

    assert response.status_code == 404


async def test_get_malformed_id_returns_422(client):
    response = await client.get(f"{URL}/abc")

    assert response.status_code == 422



async def test_cancel_returns_200_and_cancelled_status(client):
    created = await client.post(URL, json=valid_body())
    notification_id = created.json()["id"]

    response = await client.post(f"{URL}/{notification_id}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


async def test_cancel_twice_returns_409(client):
    created = await client.post(URL, json=valid_body())
    notification_id = created.json()["id"]
    await client.post(f"{URL}/{notification_id}/cancel")

    response = await client.post(f"{URL}/{notification_id}/cancel")

    assert response.status_code == 409


async def test_cancel_unknown_returns_404(client):
    response = await client.post(f"{URL}/{uuid.uuid4()}/cancel")

    assert response.status_code == 404



async def test_retry_failed_returns_202_and_publishes(client, uow, queue):
    notification = await store(uow, make_failed())

    response = await client.post(f"{URL}/{notification.id}/retry")

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert len(queue.published) == 1


async def test_retry_not_failed_returns_409(client):
    created = await client.post(URL, json=valid_body())

    response = await client.post(f"{URL}/{created.json()['id']}/retry")

    assert response.status_code == 409


async def test_retry_with_exhausted_attempts_returns_409(client, uow, queue):
    notification = await store(uow, make_failed(max_attempts=1))

    response = await client.post(f"{URL}/{notification.id}/retry")

    assert response.status_code == 409
    assert queue.published == []


async def test_retry_unknown_returns_404(client):
    response = await client.post(f"{URL}/{uuid.uuid4()}/retry")

    assert response.status_code == 404
