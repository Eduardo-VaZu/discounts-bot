"""The one documented route that skips the handlers: no rule, no transaction, polled often."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from src.persistency.checks.database import DatabaseCheck
from src.persistency.dependencies import database_check
from src.routers.health_contract import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
async def health(
    response: Response, check: Annotated[DatabaseCheck, Depends(database_check)]
) -> HealthResponse:
    if await check.is_up():
        return HealthResponse(status="ok")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="unavailable")
