"""What a handler raises. They know nothing about HTTP: the edge maps each kind to a status."""


class DomainError(Exception):
    pass


class NotFoundError(DomainError):
    pass


class ConflictError(DomainError):
    pass


class BusinessRuleError(DomainError):
    pass
