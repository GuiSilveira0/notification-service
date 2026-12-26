import httpx
import pytest

from api.routers.health import get_checks
from main import app


async def always_up() -> bool:
    return True


async def always_down() -> bool:
    return False


async def raises() -> bool:
    raise ConnectionError("sem conexão")


@pytest.fixture
async def health_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


def use_checks(checks: dict):
    app.dependency_overrides[get_checks] = lambda: checks


async def test_all_dependencies_up_returns_200(health_client):
    use_checks({"postgres": always_up, "rabbitmq": always_up})

    response = await health_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "checks": {"postgres": "up", "rabbitmq": "up"},
    }


async def test_a_dependency_down_returns_503_and_names_it(health_client):
    use_checks({"postgres": always_up, "rabbitmq": always_down})

    response = await health_client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unhealthy",
        "checks": {"postgres": "up", "rabbitmq": "down"},
    }


async def test_a_check_that_raises_counts_as_down(health_client):
    use_checks({"postgres": raises})

    response = await health_client.get("/health")

    assert response.status_code == 503
    assert response.json()["checks"] == {"postgres": "down"}


async def test_without_rabbitmq_only_postgres_is_checked(health_client):
    use_checks({"postgres": always_up})

    response = await health_client.get("/health")

    assert response.status_code == 200
    assert list(response.json()["checks"]) == ["postgres"]
