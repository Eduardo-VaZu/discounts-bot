from decimal import Decimal


def percent_off(before: Decimal, now: Decimal) -> int:
    """The discount as the whole percent every text and every topic range uses."""
    return round((before - now) / before * 100)
