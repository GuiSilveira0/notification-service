from uuid import UUID

from application.exceptions import DeliveryError
from application.ports.notification_provider import NotificationProvider
from application.ports.notification_queue import NotificationQueue
from application.ports.retry_queue import RetryQueue
from application.ports.unit_of_work import UnitOfWork
from domain.entities.notification import Notification
from domain.entities.template import Template
from domain.repositories.notification_repository import NotificationRepository
from domain.repositories.template_repository import TemplateRepository
from domain.value_objects.channel import Channel


class FakeNotificationQueue(NotificationQueue):

    def __init__(self):
        self.published: list[Notification] = []

    async def publish(self, notification: Notification) -> None:
        self.published.append(notification)


class _InMemoryStore:

    def __init__(self):
        self.committed: dict[UUID, object] = {}
        self.pending: dict[UUID, object] = {}
        self.pending_deletes: set[UUID] = set()

    def put(self, item) -> None:
        self.pending_deletes.discard(item.id)
        self.pending[item.id] = item

    def get(self, item_id: UUID):
        if item_id in self.pending_deletes:
            return None
        return self.pending.get(item_id) or self.committed.get(item_id)

    def remove(self, item_id: UUID) -> None:
        self.pending.pop(item_id, None)
        self.pending_deletes.add(item_id)

    def all(self) -> list:
        merged = {**self.committed, **self.pending}
        return [v for k, v in merged.items() if k not in self.pending_deletes]

    def commit(self) -> None:
        self.committed.update(self.pending)
        for item_id in self.pending_deletes:
            self.committed.pop(item_id, None)
        self.pending.clear()
        self.pending_deletes.clear()

    def rollback(self) -> None:
        self.pending.clear()
        self.pending_deletes.clear()


class InMemoryNotificationRepository(NotificationRepository):
    def __init__(self, store: _InMemoryStore):
        self._store = store

    async def save(self, notification: Notification) -> None:
        self._store.put(notification)

    async def get_by_id(self, notification_id: UUID) -> Notification | None:
        return self._store.get(notification_id)


class InMemoryTemplateRepository(TemplateRepository):
    def __init__(self, store: _InMemoryStore):
        self._store = store

    async def save(self, template: Template) -> None:
        self._store.put(template)

    async def get_by_id(self, template_id: UUID) -> Template | None:
        return self._store.get(template_id)

    async def get_by_name(self, name: str) -> Template | None:
        return next((t for t in self._store.all() if t.name == name), None)

    async def list_all(self) -> list[Template]:
        return self._store.all()

    async def delete(self, template_id: UUID) -> None:
        self._store.remove(template_id)


class FakeUnitOfWork(UnitOfWork):

    def __init__(self):
        self._notification_store = _InMemoryStore()
        self._template_store = _InMemoryStore()
        self.notifications = InMemoryNotificationRepository(self._notification_store)
        self.templates = InMemoryTemplateRepository(self._template_store)
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self._notification_store.commit()
        self._template_store.commit()
        self.commits += 1

    async def rollback(self) -> None:
        self._notification_store.rollback()
        self._template_store.rollback()
        self.rollbacks += 1

    @property
    def committed_notifications(self) -> list[Notification]:
        return list(self._notification_store.committed.values())

    @property
    def committed_templates(self) -> list[Template]:
        return list(self._template_store.committed.values())


class FakeRetryQueue(RetryQueue):
    def __init__(self):
        self.retries: list[tuple[Notification, int]] = []
        self.dead_letters: list[tuple[Notification, str]] = []

    async def schedule_retry(self, notification: Notification, delay_seconds: int) -> None:
        self.retries.append((notification, delay_seconds))

    async def dead_letter(self, notification: Notification, reason: str) -> None:
        self.dead_letters.append((notification, reason))


class FakeProvider(NotificationProvider):

    def __init__(self, channel: Channel = Channel.EMAIL, failures: list[Exception] | None = None):
        self.channel = channel
        self.failures = list(failures or [])
        self.sent: list[Notification] = []

    async def send(self, notification: Notification) -> None:
        if self.failures:
            raise self.failures.pop(0)
        self.sent.append(notification)


def always_failing(channel: Channel = Channel.EMAIL, reason: str = "falha simulada") -> FakeProvider:
    return FakeProvider(channel, failures=[DeliveryError(reason)] * 50)
