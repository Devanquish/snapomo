"""Asynchronous orchestrator coordinating Snapomo runs."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional, Sequence

from .config import SnapomoConfig, Viewport, device_to_viewport
from .logging_utils import get_logger
from .models import RunReport, SiteRunResult
from .paths import ensure_run_paths, ensure_site_paths
from .runner import SiteRunner
from .utils import current_run_date

logger = get_logger()


class RecorderOrchestrator:
    def __init__(
        self,
        config: SnapomoConfig,
        out_dir: Path,
        viewport: Optional[Viewport] = None,
        workers: int = 1,
        error_threshold: float = 0.3,
        dry_run: bool = False,
        with_watermark: bool = False,
        headless: bool = True,
        manual_captcha: bool = False,
    ) -> None:
        self.config = config
        self.out_dir = out_dir
        self.viewport = viewport or device_to_viewport(config.device)
        self.workers = max(1, workers)
        self.error_threshold = error_threshold
        self.dry_run = dry_run
        self.with_watermark = with_watermark
        self.headless = headless
        self.manual_captcha = manual_captcha

    async def run(self, only: Optional[Sequence[str]] = None) -> RunReport:
        run_date = current_run_date()
        run_paths = ensure_run_paths(self.out_dir, run_date)
        started_at = datetime.now(timezone.utc)

        semaphore = asyncio.Semaphore(self.workers)
        tasks = []
        site_results: list[SiteRunResult] = []

        async def worker(site_slug: str, coro):
            async with semaphore:
                logger.info("[bold cyan]Starting %s", site_slug)
                result = await coro
                status = "success" if result.success else "failed"
                logger.info("[bold cyan]%s[/] completed with %s", site_slug, status)
                site_results.append(result)

        for site in self.config.iter_sites(only):
            site_paths = ensure_site_paths(self.out_dir, run_date, site.slug, self.viewport_label)
            runner = SiteRunner(
                site=site,
                viewport=self.viewport,
                paths=site_paths,
                scroll=self.config.scroll,
                limits=self.config.limits,
                run_date=run_date,
                dry_run=self.dry_run,
                with_watermark=self.with_watermark,
                headless=self.headless,
                manual_captcha=self.manual_captcha,
            )
            tasks.append(asyncio.create_task(worker(site.slug, runner.run())))

        if tasks:
            await asyncio.gather(*tasks)

        ended_at = datetime.now(timezone.utc)
        total_sites = len(site_results)
        succeeded = sum(1 for result in site_results if result.success)
        failed = total_sites - succeeded
        site_results.sort(key=lambda item: item.slug)
        report = RunReport(
            run_date=run_date.isoformat(),
            started_at=started_at,
            ended_at=ended_at,
            total_sites=total_sites,
            succeeded=succeeded,
            failed=failed,
            error_threshold=self.error_threshold,
            site_results=site_results,
        )
        return report

    @property
    def viewport_label(self) -> str:
        return f"desktop-{self.viewport.width}x{self.viewport.height}"


async def run_orchestration(
    config: SnapomoConfig,
    out_dir: Path,
    only: Optional[Sequence[str]],
    viewport: Optional[Viewport],
    workers: int,
    dry_run: bool,
    with_watermark: bool,
    error_threshold: float,
    headless: bool,
    manual_captcha: bool,
) -> RunReport:
    orchestrator = RecorderOrchestrator(
        config=config,
        out_dir=out_dir,
        viewport=viewport,
        workers=workers,
        dry_run=dry_run,
        with_watermark=with_watermark,
        error_threshold=error_threshold,
        headless=headless,
        manual_captcha=manual_captcha,
    )
    return await orchestrator.run(only=only)
