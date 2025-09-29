"""Per-site execution logic."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from typing import List, Optional, Tuple

from playwright.async_api import Page
from tenacity import AsyncRetrying, RetryError, stop_after_attempt, wait_fixed

from .browser import BrowserController
from .config import LimitsConfig, ScrollConfig, SiteConfig, Viewport
from .interaction import InteractionLayer
from .models import PageVisit, SiteCoverage, SiteRunResult, VideoArtifact
from .navigator import Navigator
from .paths import SitePaths
from .recorder import Recorder


class SiteRunner:
    def __init__(
        self,
        site: SiteConfig,
        viewport: Viewport,
        paths: SitePaths,
        scroll: ScrollConfig,
        limits: LimitsConfig,
        run_date: date,
        dry_run: bool = False,
        with_watermark: bool = False,
        headless: bool = True,
        manual_captcha: bool = False,
    ) -> None:
        self.site = site
        self.viewport = viewport
        self.paths = paths
        self.scroll = scroll
        self.limits = limits
        self.run_date = run_date
        self.dry_run = dry_run
        self.with_watermark = with_watermark
        self.headless = headless
        self.manual_captcha = manual_captcha
        self.logs: List[str] = []

    def log(self, message: str) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        self.logs.append(f"{timestamp} {message}")

    async def run(self) -> SiteRunResult:
        started_at = datetime.now(timezone.utc)
        coverage = SiteCoverage()
        videos: List[VideoArtifact] = []
        notes: List[str] = []
        error: str | None = None
        success = True
        try:
            if self.dry_run:
                notes.append("Dry run: no browser automation executed")
            else:
                success, error, videos, coverage = await self._execute()
        except Exception as exc:  # pragma: no cover - defensive
            success = False
            error = str(exc)
            self.log(f"fatal error: {error}")
        ended_at = datetime.now(timezone.utc)
        return SiteRunResult(
            slug=self.site.slug,
            url=self.site.url,
            success=success,
            started_at=started_at,
            ended_at=ended_at,
            viewport_label=f"desktop-{self.viewport.width}x{self.viewport.height}",
            videos=videos,
            coverage=coverage,
            notes=notes,
            error=error,
            log_lines=self.logs,
        )

    async def _execute(self) -> Tuple[bool, str | None, List[VideoArtifact], SiteCoverage]:
        navigator = Navigator(self.site, self.limits)
        recorder = Recorder(self.paths, self.run_date, with_watermark=self.with_watermark)
        coverage = SiteCoverage()
        videos: List[VideoArtifact] = []
        success = True
        errors: List[str] = []

        async with BrowserController(
            viewport=self.viewport,
            video_dir=self.paths.video_root,
            headless=self.headless,
        ) as browser:
            main_page = await browser.new_page()
            await self._prepare_page(main_page)
            await self._primary_tour(main_page)
            await recorder.capture_cover(main_page)
            primary_queue = await navigator.collect_primary_queue(main_page)
            self._trim_queue(primary_queue)
            navigator.mark_visited(self.site.url)
            coverage.visited_pages = 1
            coverage.depth_max = 0
            coverage.discovered_links = navigator.state.discovered
            artifact = await self._finalize_page(main_page, recorder, "main", "/")
            if artifact:
                videos.append(artifact)

            queue: List[PageVisit] = list(primary_queue)
            while queue and coverage.visited_pages < self.limits.max_pages:
                visit = queue.pop(0)
                navigator.mark_visited(visit.url)
                coverage.visited_pages += 1
                coverage.depth_max = max(coverage.depth_max, visit.depth)
                page = await browser.new_page()
                try:
                    await self._visit_secondary(page, visit, navigator, queue)
                except Exception as exc:
                    msg = f"secondary visit failed: {visit.url} ({exc})"
                    self.log(msg)
                    errors.append(msg)
                    success = False
                finally:
                    artifact = await self._finalize_page(page, recorder, visit.role, visit.path)
                    if artifact:
                        videos.append(artifact)
                coverage.discovered_links = navigator.state.discovered

        return success, (errors[0] if errors else None), videos, coverage

    async def _prepare_page(self, page: Page) -> None:
        self.log(f"open {self.site.url}")
        await self._goto_with_retry(page, self.site.url)
        try:
            await page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            await page.wait_for_timeout(2000)
        if not await self._handle_captcha(page):
            raise RuntimeError("Не удалось пройти защиту Cloudflare")
        interactions = InteractionLayer(page)
        await interactions.accept_cookies()
        await interactions.close_modals()

    async def _primary_tour(self, page: Page) -> None:
        interactions = InteractionLayer(page)
        await interactions.hover_primary_nav()
        await interactions.open_tabs()
        await interactions.open_accordions()
        await interactions.advance_carousels()
        await interactions.smooth_scroll(self.scroll.main_seconds)
        await page.wait_for_timeout(700)

    def _trim_queue(self, queue: List[PageVisit]) -> None:
        limit = max(self.limits.max_pages - 1, 0)
        if len(queue) > limit:
            del queue[limit:]

    async def _visit_secondary(self, page: Page, visit: PageVisit, navigator: Navigator, queue: List[PageVisit]) -> None:
        self.log(f"visit depth={visit.depth} {visit.url}")
        await self._goto_with_retry(page, visit.url)
        interactions = InteractionLayer(page)
        await interactions.accept_cookies()
        await interactions.close_modals()
        await interactions.smooth_scroll(self.scroll.page_seconds)
        if visit.depth < self.limits.max_depth:
            new_links = await navigator.collect_secondary_links(page, visit.depth)
            for link in new_links:
                if len(queue) >= self.limits.max_pages:
                    break
                queue.append(link)
        await page.wait_for_timeout(600)

    async def _finalize_page(
        self, page: Page, recorder: Recorder, role: str, path: str
    ) -> Optional[VideoArtifact]:
        try:
            await page.close()
        except Exception as exc:  # pragma: no cover - defensive
            self.log(f"page close failed for {path}: {exc}")
        try:
            return await recorder.capture_page_video(page, role, path)
        except Exception as exc:  # pragma: no cover - defensive
            self.log(f"video capture failed for {path}: {exc}")
            return None

    async def _goto_with_retry(self, page: Page, url: str, wait_until: str = "domcontentloaded", timeout: int = 45000) -> None:
        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(3),
                wait=wait_fixed(2),
                reraise=True,
            ):
                with attempt:
                    await page.goto(url, wait_until=wait_until, timeout=timeout)
        except RetryError as exc:
            last = exc.last_attempt.exception()
            self.log(f"goto failed for {url}: {last}")
            raise last

    async def _handle_captcha(self, page: Page) -> bool:
        if not await self._is_captcha_visible(page):
            return True
        self.log("обнаружена капча Cloudflare")
        if not self.manual_captcha:
            return False
        await asyncio.to_thread(
            input,
            "Капча обнаружена. Решите её в окне браузера и нажмите Enter здесь для продолжения...",
        )
        for _ in range(30):
            if not await self._is_captcha_visible(page):
                self.log("капча успешно решена")
                return True
            await page.wait_for_timeout(1000)
        self.log("капча не была решена пользователем вовремя")
        return False

    async def _is_captcha_visible(self, page: Page) -> bool:
        try:
            title = (await page.title()).lower()
        except Exception:
            title = ""
        if "just a moment" in title or "verify you are human" in title:
            return True
        locator = page.locator("text=/verify you are human/i")
        try:
            if await locator.count() > 0:
                return True
        except Exception:
            pass
        return False
