"""Reusable interaction helpers for site exploration."""

from __future__ import annotations

import math

from playwright.async_api import Page

from .logging_utils import get_logger

logger = get_logger(__name__)

COOKIE_TEXTS = [
    "accept",
    "agree",
    "got it",
    "allow",
    "ok",
    "understand",
    "принять",
    "хорошо",
    "согласен",
]

COOKIE_SELECTORS = [
    "button[aria-label*='cookie' i]",
    "button[data-testid*='cookie' i]",
    "button.cta",
    "button.accept",
    "#onetrust-accept-btn-handler",
    "#accept-cookies",
]


class InteractionLayer:
    def __init__(self, page: Page) -> None:
        self.page = page

    async def accept_cookies(self) -> bool:
        accepted = await self._click_cookie_buttons()
        if accepted:
            logger.debug("Cookie banner dismissed via text search")
            return True
        for selector in COOKIE_SELECTORS:
            try:
                locator = self.page.locator(selector)
                if await locator.count() > 0:
                    await locator.first.click(timeout=2000)
                    logger.debug("Cookie banner dismissed via selector %s", selector)
                    return True
            except Exception:
                continue
        return False

    async def _click_cookie_buttons(self) -> bool:
        for text in COOKIE_TEXTS:
            try:
                locator = self.page.get_by_role("button", name=text, exact=False)
                if await locator.count() > 0:
                    await locator.first.click(timeout=2000)
                    return True
            except Exception:
                continue
        return False

    async def hover_primary_nav(self, limit: int = 4) -> None:
        try:
            nav_items = self.page.locator("header nav a, [role='navigation'] a")
            count = min(await nav_items.count(), limit)
            for idx in range(count):
                await nav_items.nth(idx).hover()
                await self.page.wait_for_timeout(400)
        except Exception:
            logger.debug("Navigation hover skipped")

    async def open_tabs(self, limit: int = 2) -> None:
        try:
            tablist = self.page.locator("[role='tablist'] [role='tab'], .tabs button")
            count = min(await tablist.count(), limit)
            for idx in range(count):
                await tablist.nth(idx).click()
                await self.page.wait_for_timeout(500)
        except Exception:
            logger.debug("Tab interactions skipped")

    async def open_accordions(self, limit: int = 2) -> None:
        try:
            accordions = self.page.locator("details summary, [data-accordion] button, .accordion button")
            count = min(await accordions.count(), limit)
            for idx in range(count):
                await accordions.nth(idx).click()
                await self.page.wait_for_timeout(500)
        except Exception:
            logger.debug("Accordion interactions skipped")

    async def advance_carousels(self, steps: int = 2) -> None:
        selectors = [
            "button[aria-label='Next']",
            "button.slick-next",
            "button.owl-next",
            "button[aria-label*='next slide' i]",
        ]
        for selector in selectors:
            locator = self.page.locator(selector)
            try:
                if await locator.count() == 0:
                    continue
                for _ in range(steps):
                    await locator.first.click()
                    await self.page.wait_for_timeout(600)
                break
            except Exception:
                continue

    async def close_modals(self) -> None:
        selectors = [
            "button[aria-label='Close']",
            "button[aria-label*='close' i]",
            "button[data-testid='close']",
            ".modal button.close",
        ]
        for selector in selectors:
            try:
                locator = self.page.locator(selector)
                if await locator.count() > 0:
                    await locator.first.click()
                    await self.page.wait_for_timeout(400)
                    break
            except Exception:
                continue

    async def smooth_scroll(self, duration_sec: float = 12.0) -> None:
        steps = max(8, int(duration_sec * 12))
        delay_ms = max(50, int(duration_sec * 1000 / steps))
        for step in range(steps):
            fraction = (step + 1) / steps
            ease = self._ease_in_out(fraction)
            await self.page.evaluate(
                "percentage => {\n                    const max = Math.max(document.body.scrollHeight - window.innerHeight, 0);\n                    window.scrollTo({ top: percentage * max, behavior: 'auto' });\n                }",
                ease,
            )
            await self.page.wait_for_timeout(delay_ms)
        await self.page.wait_for_timeout(800)

    @staticmethod
    def _ease_in_out(value: float) -> float:
        return 0.5 * (1 - math.cos(math.pi * value))
