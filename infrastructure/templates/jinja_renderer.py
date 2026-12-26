from jinja2 import StrictUndefined, TemplateError
from jinja2.sandbox import SandboxedEnvironment

from application.exceptions import TemplateRenderError
from application.ports.template_renderer import TemplateRenderer


class JinjaTemplateRenderer(TemplateRenderer):

    def __init__(self):
        self._env = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False)

    def validate(self, template: str) -> None:
        try:
            self._env.parse(template)
        except TemplateError as error:
            raise TemplateRenderError(f"Template inválido: {error}") from error

    def render(self, template: str, variables: dict) -> str:
        try:
            return self._env.from_string(template).render(**variables)
        except TemplateError as error:
            raise TemplateRenderError(f"Falha ao renderizar o template: {error}") from error
