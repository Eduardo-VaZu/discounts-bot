import pytest

from src.routers.http.domain_error_handlers import status_for
from src.shared.domain.errors import BusinessRuleError, ConflictError, DomainError, NotFoundError


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (NotFoundError("missing"), 404),
        (ConflictError("taken"), 409),
        (BusinessRuleError("not allowed"), 422),
        (DomainError("unmapped"), 500),
    ],
)
def test_maps_each_domain_error_to_its_status(error: DomainError, expected: int) -> None:
    assert status_for(error) == expected
