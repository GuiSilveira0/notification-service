from uuid import UUID

from application.dto.template import CreateTemplateCommand, TemplateDetails, UpdateTemplateCommand
from application.exceptions import TemplateAlreadyExists, TemplateNotFound
from application.ports.template_renderer import TemplateRenderer
from application.ports.unit_of_work import UnitOfWork
from domain.entities.template import Template


def _validate_syntax(renderer: TemplateRenderer, body: str, subject: str | None) -> None:
    renderer.validate(body)
    if subject is not None:
        renderer.validate(subject)


class CreateTemplateUseCase:
    def __init__(self, uow: UnitOfWork, renderer: TemplateRenderer):
        self._uow = uow
        self._renderer = renderer

    async def execute(self, command: CreateTemplateCommand) -> TemplateDetails:
        _validate_syntax(self._renderer, command.body_template, command.subject_template)

        async with self._uow:
            if await self._uow.templates.get_by_name(command.name) is not None:
                raise TemplateAlreadyExists(command.name)

            template = Template(
                name=command.name,
                channel=command.channel,
                body_template=command.body_template,
                subject_template=command.subject_template,
            )
            await self._uow.templates.save(template)
            await self._uow.commit()

        return TemplateDetails.from_entity(template)


class GetTemplateUseCase:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def execute(self, template_id: UUID) -> TemplateDetails:
        async with self._uow:
            template = await self._uow.templates.get_by_id(template_id)

        if template is None:
            raise TemplateNotFound(template_id)
        return TemplateDetails.from_entity(template)


class ListTemplatesUseCase:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def execute(self) -> list[TemplateDetails]:
        async with self._uow:
            templates = await self._uow.templates.list_all()
        return [TemplateDetails.from_entity(template) for template in templates]


class UpdateTemplateUseCase:
    def __init__(self, uow: UnitOfWork, renderer: TemplateRenderer):
        self._uow = uow
        self._renderer = renderer

    async def execute(self, command: UpdateTemplateCommand) -> TemplateDetails:
        _validate_syntax(self._renderer, command.body_template, command.subject_template)

        async with self._uow:
            template = await self._uow.templates.get_by_id(command.template_id)
            if template is None:
                raise TemplateNotFound(command.template_id)

            same_name = await self._uow.templates.get_by_name(command.name)
            if same_name is not None and same_name.id != template.id:
                raise TemplateAlreadyExists(command.name)

            template.update(
                name=command.name,
                body_template=command.body_template,
                subject_template=command.subject_template,
            )
            await self._uow.templates.save(template)
            await self._uow.commit()

        return TemplateDetails.from_entity(template)


class DeleteTemplateUseCase:
    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    async def execute(self, template_id: UUID) -> None:
        async with self._uow:
            if await self._uow.templates.get_by_id(template_id) is None:
                raise TemplateNotFound(template_id)
            await self._uow.templates.delete(template_id)
            await self._uow.commit()
