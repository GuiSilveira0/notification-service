import pytest

from application.exceptions import TemplateRenderError
from infrastructure.templates.jinja_renderer import JinjaTemplateRenderer


@pytest.fixture
def renderer():
    return JinjaTemplateRenderer()


def test_renders_variables(renderer):
    assert renderer.render("Olá {{ nome }}!", {"nome": "Maria"}) == "Olá Maria!"


def test_renders_control_flow(renderer):
    template = "{% for item in itens %}{{ item }};{% endfor %}"

    assert renderer.render(template, {"itens": [1, 2, 3]}) == "1;2;3;"


def test_missing_variable_is_an_error(renderer):
    with pytest.raises(TemplateRenderError):
        renderer.render("Olá {{ nome }}", {})


def test_invalid_syntax_is_an_error_on_render(renderer):
    with pytest.raises(TemplateRenderError):
        renderer.render("Olá {{ nome", {"nome": "x"})


def test_validate_accepts_valid_and_rejects_invalid_syntax(renderer):
    renderer.validate("Olá {{ nome }}")

    with pytest.raises(TemplateRenderError):
        renderer.validate("{% if %}")


def test_validate_does_not_require_variables(renderer):
    renderer.validate("{{ qualquer_coisa }}")


def test_does_not_escape_html(renderer):
    assert renderer.render("{{ texto }}", {"texto": "<b>oi</b>"}) == "<b>oi</b>"


def test_sandbox_blocks_access_to_python_internals(renderer):
    with pytest.raises(TemplateRenderError):
        renderer.render("{{ ''.__class__.__mro__ }}", {})
