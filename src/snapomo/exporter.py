"""Export artefacts (manifest, reports, logs)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .models import RunReport, SiteRunResult


class RunExporter:
    def __init__(self, out_dir: Path) -> None:
        self.out_dir = out_dir

    def _run_root(self, report: RunReport) -> Path:
        root = self.out_dir / report.run_date
        root.mkdir(parents=True, exist_ok=True)
        return root

    def write_run_report(self, report: RunReport) -> Path:
        run_root = self._run_root(report)
        report_path = run_root / "run_report.json"
        payload = {
            "run": {
                "date": report.run_date,
                "started_at": report.started_at.isoformat(),
                "ended_at": report.ended_at.isoformat(),
                "total_sites": report.total_sites,
                "succeeded": report.succeeded,
                "failed": report.failed,
                "error_rate": report.error_rate,
                "error_threshold": report.error_threshold,
            },
            "sites": [self._site_summary(site) for site in report.site_results],
        }
        report_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return report_path

    def write_site_manifests(self, report: RunReport) -> None:
        for site in report.site_results:
            self._write_manifest(report, site)

    def flush_site_logs(self, report: RunReport) -> None:
        for site in report.site_results:
            log_path = self._log_path(report, site)
            if not site.log_lines:
                continue
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text("\n".join(site.log_lines) + "\n", encoding="utf-8")

    def _write_manifest(self, report: RunReport, site: SiteRunResult) -> None:
        site_root = self._site_root(report, site)
        site_root.mkdir(parents=True, exist_ok=True)
        manifest_path = site_root / "manifest.json"
        manifest = {
            "site": {"slug": site.slug, "url": site.url},
            "run": {
                "date": report.run_date,
                "viewport": site.viewport_label,
                "app_version": "0.1.0",
            },
            "videos": [
                {
                    "role": video.role,
                    "file": video.file,
                    "duration_sec": video.duration_sec,
                    "path": video.path,
                }
                for video in site.videos
            ],
            "coverage": {
                "discovered_links": site.coverage.discovered_links,
                "visited_pages": site.coverage.visited_pages,
                "depth_max": site.coverage.depth_max,
            },
            "notes": site.notes,
            "error": site.error,
        }
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def _site_root(self, report: RunReport, site: SiteRunResult) -> Path:
        return self._run_root(report) / site.slug / site.viewport_label

    def _log_path(self, report: RunReport, site: SiteRunResult) -> Path:
        date_prefix = report.run_date.replace("-", "")
        return self._site_root(report, site) / f"{date_prefix}_{site.slug}.log"

    def _site_summary(self, site: SiteRunResult) -> dict:
        return {
            "slug": site.slug,
            "url": site.url,
            "success": site.success,
            "duration": site.duration,
            "videos": len(site.videos),
            "notes": site.notes,
            "error": site.error,
        }
