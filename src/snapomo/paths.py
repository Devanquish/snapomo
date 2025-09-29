"""Filesystem layout helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(slots=True)
class SitePaths:
    site_root: Path
    video_root: Path
    log_file: Path
    manifest_file: Path
    cover_file: Path


@dataclass(slots=True)
class RunPaths:
    run_root: Path
    report_file: Path


def ensure_site_paths(base_out: Path, run_date: date, slug: str, viewport_label: str) -> SitePaths:
    run_root = base_out / run_date.strftime("%Y-%m-%d")
    site_root = run_root / slug / viewport_label
    site_root.mkdir(parents=True, exist_ok=True)

    video_root = site_root
    log_file = site_root / f"{run_date.strftime('%Y%m%d')}_{slug}.log"
    manifest_file = site_root / "manifest.json"
    cover_file = site_root / f"{run_date.strftime('%Y%m%d')}_cover.jpg"
    return SitePaths(
        site_root=site_root,
        video_root=video_root,
        log_file=log_file,
        manifest_file=manifest_file,
        cover_file=cover_file,
    )


def ensure_run_paths(base_out: Path, run_date: date) -> RunPaths:
    run_root = base_out / run_date.strftime("%Y-%m-%d")
    run_root.mkdir(parents=True, exist_ok=True)
    report_file = run_root / "run_report.json"
    return RunPaths(run_root=run_root, report_file=report_file)
