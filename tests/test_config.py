from pathlib import Path

from snapomo.config import load_config


def test_load_example_config(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parents[1] / "config" / "example.yaml"
    cfg = load_config(src)
    assert cfg.device == "desktop-1366x768"
    assert [site.slug for site in cfg.sites] == ["openai"]
    assert cfg.scroll.main_seconds == 44
    assert cfg.limits.max_pages == 18
