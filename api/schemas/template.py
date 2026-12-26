from dataclasses import asdict
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

from application.dto.template import TemplateDetails
from domain.value_objects.channel import Channel


class CreateTemplateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    channel: Channel
    body_template: str = Field(min_length=1)
    subject_template: str | None = Field(default=None, max_length=998)


class UpdateTemplateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    body_template: str = Field(min_length=1)
    subject_template: str | None = Field(default=None, max_length=998)


class TemplateSchema(BaseModel):
    id: UUID
    name: str
    channel: str
    subject_template: str | None
    body_template: str
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @classmethod
    def from_details(cls, details: TemplateDetails) -> "TemplateSchema":
        return cls(**asdict(details))
