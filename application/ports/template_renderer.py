from abc import ABC, abstractmethod


class TemplateRenderer(ABC):
    @abstractmethod
    def validate(self, template: str) -> None:
        pass

    @abstractmethod
    def render(self, template: str, variables: dict) -> str:
        pass
