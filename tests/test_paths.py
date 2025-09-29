from datetime import date
from pathlib import Path

from snapomo.paths import ensure_run_paths, ensure_site_paths


def test_site_paths(tmp_path: Path) -> None:
    run_date = date(2025, 7, 1)
    paths = ensure_site_paths(tmp_path, run_date, "example-com", "desktop-1366x768")
    assert paths.site_root.exists()
    assert paths.video_root.exists()
    assert paths.manifest_file.name == "manifest.json"


def test_run_paths(tmp_path: Path) -> None:
    run_date = date(2025, 7, 1)
    run_paths = ensure_run_paths(tmp_path, run_date)
    assert run_paths.run_root.exists()
    assert run_paths.report_file.name == "run_report.json"
