from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from playwright.async_api import Browser, async_playwright

from src.config import get_settings


@asynccontextmanager
async def open_browser() -> AsyncGenerator[Browser]:
    """A Chromium of the browser service, for a store that needs JavaScript. Closed on exit."""
    async with async_playwright() as playwright:
        browser = await playwright.chromium.connect(get_settings().browser_ws_endpoint)
        try:
            yield browser
        finally:
            await browser.close()
