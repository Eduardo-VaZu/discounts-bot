"""The one place a domain error becomes an HTTP status. An unmapped one is a 500, on purpose."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from src.shared.domain import BusinessRuleError, ConflictError, DomainError, NotFoundError

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    BusinessRuleError: status.HTTP_422_UNPROCESSABLE_CONTENT,
}

_logger = logging.getLogger(__name__)


def status_for(error: DomainError) -> int:
    for kind, code in _STATUS_BY_ERROR.items():
        if isinstance(error, kind):
            return code
    return status.HTTP_500_INTERNAL_SERVER_ERROR


async def _handle(_request: Request, error: Exception) -> JSONResponse:
    code = status_for(error) if isinstance(error, DomainError) else 500
    if code == status.HTTP_500_INTERNAL_SERVER_ERROR:
        _logger.exception("unmapped error", exc_info=error)
        return JSONResponse(status_code=code, content={"detail": "Internal server error"})
    return JSONResponse(status_code=code, content={"detail": str(error)})


def register_domain_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _handle)
