import asyncio
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import text

from infrastructure.persistence.database import async_session

router = APIRouter(tags=["health"])

CHECK_TIMEOUT_SECONDS = 3

Check = Callable[[], Awaitable[bool]]


async def check_postgres() -> bool:
    async with async_session() as session:
        await session.execute(text("SELECT 1"))
    return True


def get_checks(request: Request) -> dict[str, Check]:
    checks: dict[str, Check] = {"postgres": check_postgres}

    messaging = getattr(request.app.state, "messaging", None)
    if messaging is not None:
        async def check_rabbitmq() -> bool:
            return messaging.is_connected

        checks["rabbitmq"] = check_rabbitmq
    return checks


async def _run(check: Check) -> str:
    try:
        ok = await asyncio.wait_for(check(), timeout=CHECK_TIMEOUT_SECONDS)
    except Exception:
        return "down"
    return "up" if ok else "down"


@router.get("/health")
async def health_check(response: Response, checks: dict[str, Check] = Depends(get_checks)):
    results = dict(zip(checks, await asyncio.gather(*(_run(check) for check in checks.values()))))

    healthy = all(result == "up" for result in results.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "healthy" if healthy else "unhealthy", "checks": results}
