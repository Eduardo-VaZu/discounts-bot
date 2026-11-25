from httpx import AsyncClient, AsyncHTTPTransport, Timeout

# Many stores turn away a client that does not look like a browser.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
)


def new_http_client() -> AsyncClient:
    """The client a round shares across stores: one connection pool, the same headers."""
    return AsyncClient(
        headers={"User-Agent": USER_AGENT, "Accept-Language": "es-PE,es;q=0.9"},
        timeout=Timeout(20.0),
        follow_redirects=True,
        transport=AsyncHTTPTransport(retries=2),  # retries failed connections only
    )
