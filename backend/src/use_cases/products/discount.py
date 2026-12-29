from decimal import Decimal


def percent_off(before: Decimal, now: Decimal) -> int:
    """The discount as the whole percent every text and every topic range uses. Nothing is free,
    so a price error that rounds to 100 is a 99: the ranges of the topics end there."""
    return min(round((before - now) / before * 100), 99)
