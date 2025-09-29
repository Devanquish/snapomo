"""Browser controller built on Playwright."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from .config import Viewport
from .logging_utils import get_logger

logger = get_logger(__name__)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15"
)


class BrowserController:
    def __init__(
        self,
        viewport: Viewport,
        video_dir: Path,
        headless: bool = True,
        slow_mo_ms: int | None = None,
        user_agent: Optional[str] = None,
    ) -> None:
        self.viewport = viewport
        self.video_dir = video_dir
        self.headless = headless
        self.slow_mo_ms = slow_mo_ms
        self.user_agent = user_agent or DEFAULT_USER_AGENT
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None

    async def __aenter__(self) -> "BrowserController":
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            slow_mo=self.slow_mo_ms,
            args=[
                "--disable-notifications",
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
            ],
            ignore_default_args=["--enable-automation"],
        )
        context_kwargs = {
            "viewport": {"width": self.viewport.width, "height": self.viewport.height},
            "record_video_dir": str(self.video_dir),
            "record_video_size": {
                "width": self.viewport.width,
                "height": self.viewport.height,
            },
            "device_scale_factor": 1,
            "accept_downloads": False,
        }
        if self.user_agent:
            context_kwargs["user_agent"] = self.user_agent
        self._context = await self._browser.new_context(**context_kwargs)
        await self._context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self._safe_close(self._close_context, "context")
        await self._safe_close(self._close_browser, "browser")
        await self._safe_close(self._stop_playwright, "playwright")

    async def _safe_close(self, closer, label: str) -> None:
        try:
            await closer()
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("failed to close %s: %s", label, exc)

    async def _close_context(self) -> None:
        if self._context:
            try:
                await self._context.close()
            finally:
                self._context = None

    async def _close_browser(self) -> None:
        if self._browser:
            try:
                await self._browser.close()
            finally:
                self._browser = None

    async def _stop_playwright(self) -> None:
        if self._playwright:
            try:
                await self._playwright.stop()
            finally:
                self._playwright = None

    @property
    def context(self) -> BrowserContext:
        if not self._context:
            raise RuntimeError("BrowserContext not initialised")
        return self._context

    async def new_page(self) -> Page:
        return await self.context.new_page()
