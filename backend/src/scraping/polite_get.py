"""One request to a store, politely: a pause before it and a few more tries when the store asks
for them. Every store that reads many pages goes through here."""

from collections.abc import Awaitable, Callable, Mapping

from httpx import AsyncClient, Response, TransportError

# A store that answers 429 or 5xx is asked again after a pause that doubles; the last attempt's
# error goes up. A 4xx other than 429 will not change by asking again.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
ATTEMPTS = 3
BACKOFF_SECONDS = 2.0
MAX_RETRY_WAIT = 30.0
# Requests of a round (departments, re-reads) that fail one after another, each already retried:
# the store is limiting or down, and going on only hits it harder.
FAILURES_BEFORE_GIVING_UP = 3


class StoreUnavailable(Exception):
    """The store failed several requests in a row after retrying: the round gives it up."""


async def polite_get(
    http: AsyncClient,
    url: str,
    pause_seconds: float,
    sleep: Callable[[float], Awaitable[None]],
    params: Mapping[str, str | int | list[str]] | None = None,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """A 304 comes back as it is: only the caller knows what it asked conditionally."""
    for attempt in range(1, ATTEMPTS):
        await sleep(pause_seconds)  # one request at a time, never in a burst
        try:
            response = await http.get(url, params=params, headers=headers)
        except TransportError:
            await sleep(_wait(attempt, None))
            continue
        if response.status_code not in RETRY_STATUSES:
            if response.status_code != 304:
                response.raise_for_status()
            return response
        await sleep(_wait(attempt, response.headers.get("Retry-After")))
    await sleep(pause_seconds)
    response = await http.get(url, params=params, headers=headers)
    if response.status_code != 304:
        response.raise_for_status()
    return response


def _wait(attempt: int, retry_after: str | None) -> float:
    """What the store asks for (seconds), else a pause that doubles with each attempt."""
    if retry_after is not None and retry_after.isdigit():
        return min(float(retry_after), MAX_RETRY_WAIT)
    return BACKOFF_SECONDS * 2 ** (attempt - 1)
