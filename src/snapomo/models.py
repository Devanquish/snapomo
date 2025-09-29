"""Shared dataclasses for Snapomo run results."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass(slots=True)
class VideoArtifact:
    role: str
    file: str
    duration_sec: float
    path: str


@dataclass(slots=True)
class SiteCoverage:
    discovered_links: int = 0
    visited_pages: int = 0
    depth_max: int = 0


@dataclass(slots=True)
class PageVisit:
    url: str
    path: str
    depth: int
    role: str = "page"


@dataclass(slots=True)
class SiteRunResult:
    slug: str
    url: str
    success: bool
    started_at: datetime
    ended_at: datetime
    viewport_label: str
    videos: List[VideoArtifact] = field(default_factory=list)
    coverage: SiteCoverage = field(default_factory=SiteCoverage)
    notes: List[str] = field(default_factory=list)
    error: Optional[str] = None
    log_lines: List[str] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return (self.ended_at - self.started_at).total_seconds()


@dataclass(slots=True)
class RunReport:
    run_date: str
    started_at: datetime
    ended_at: datetime
    total_sites: int
    succeeded: int
    failed: int
    error_threshold: float
    site_results: List[SiteRunResult]

    @property
    def error_rate(self) -> float:
        if self.total_sites == 0:
            return 0.0
        return self.failed / self.total_sites

    @property
    def exit_code(self) -> int:
        return 1 if self.error_rate > self.error_threshold else 0
