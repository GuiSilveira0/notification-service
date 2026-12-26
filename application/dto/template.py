from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from domain.entities.template import Template
from domain.value_objects.channel import Channel


@dataclass(frozen=True, kw_only=True)
class CreateTemplateCommand:
    name: str
    channel: Channel
    body_template: str
    subject_template: str | None = None

    def __post_init__(self):
        if not self.name.strip():
            raise ValueError("O nome do template não pode ser vazio")
        if not self.body_template.strip():
            raise ValueError("O corpo do template não pode ser vazio")


@dataclass(frozen=True, kw_only=True)
class UpdateTemplateCommand:
    template_id: UUID
    name: str
    body_template: str
    subject_template: str | None = None

    def __post_init__(self):
        if not self.name.strip():
            raise ValueError("O nome do template não pode ser vazio")
        if not self.body_template.strip():
            raise ValueError("O corpo do template não pode ser vazio")


@dataclass(frozen=True, kw_only=True)
class TemplateDetails:
    id: UUID
    name: str
    channel: str
    subject_template: str | None
    body_template: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, template: Template) -> "TemplateDetails":
        return cls(
            id=template.id,
            name=template.name,
            channel=template.channel.value,
            subject_template=template.subject_template,
            body_template=template.body_template,
            created_at=template.created_at,
            updated_at=template.updated_at,
        )
