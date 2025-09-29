"""Configuration models and helpers for Snapomo."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Literal, Optional

import re
import yaml
from pydantic import BaseModel, Field, ValidationError, model_validator


class ScrollConfig(BaseModel):
    main_seconds: float = Field(default=22.0, ge=1.0, description="Scroll duration for main page")
    page_seconds: float = Field(default=12.0, ge=1.0, description="Scroll duration for secondary pages")


class LimitsConfig(BaseModel):
    header_links: int = Field(default=8, ge=0)
    footer_links: int = Field(default=8, ge=0)
    max_pages: int = Field(default=16, ge=1)
    max_depth: int = Field(default=2, ge=0)


class ExtraClick(BaseModel):
    selector: str
    action: Literal["click", "hover"] = "click"
    delay_ms: int | None = Field(default=None, ge=0)


class SiteOverride(BaseModel):
    slug: str
    ignore_patterns: List[str] = Field(default_factory=list)
    extra_clicks: List[ExtraClick] = Field(default_factory=list)


class SiteConfig(BaseModel):
    slug: str
    url: str
    enabled: bool = True
    notes: Optional[str] = None
    ignore_patterns: List[str] = Field(default_factory=list)
    extra_clicks: List[ExtraClick] = Field(default_factory=list)

    @model_validator(mode="after")
    def _normalize_slug(self) -> "SiteConfig":
        self.slug = self.slug.strip()
        if not self.slug:
            raise ValueError("slug must not be empty")
        return self


class SnapomoConfig(BaseModel):
    device: str = Field(default="desktop-1366x768")
    scroll: ScrollConfig = Field(default_factory=ScrollConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    sites: List[SiteConfig]
    overrides: List[SiteOverride] = Field(default_factory=list)

    def iter_sites(self, only: Optional[Iterable[str]] = None) -> Iterable[SiteConfig]:
        allowed = {slug.strip() for slug in only} if only else None
        for site in self.sites:
            if allowed is not None and site.slug not in allowed:
                continue
            if not site.enabled:
                continue
            yield self.apply_overrides(site)

    def apply_overrides(self, site: SiteConfig) -> SiteConfig:
        merged = site.model_copy(deep=True)
        for override in self.overrides:
            if override.slug != site.slug:
                continue
            if override.ignore_patterns:
                merged.ignore_patterns = list({*merged.ignore_patterns, *override.ignore_patterns})
            if override.extra_clicks:
                merged.extra_clicks.extend(override.extra_clicks)
        return merged


def load_config(path: str | Path) -> SnapomoConfig:
    """Load configuration from YAML/JSON path."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    try:
        return SnapomoConfig.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(exc) from exc


@dataclass(slots=True)
class Viewport:
    width: int
    height: int

    @classmethod
    def from_string(cls, value: str) -> "Viewport":
        try:
            width_str, height_str = value.lower().split("x", 1)
            width = int(width_str)
            height = int(height_str)
            if width % 2 != 0:
                width += 1
            if height % 2 != 0:
                height += 1
            return cls(width=width, height=height)
        except Exception as exc:  # pragma: no cover - defensive
            raise ConfigError(f"Invalid viewport value: {value}") from exc


class ConfigError(RuntimeError):
    """Raised when configuration parsing fails."""


def device_to_viewport(device: str) -> Viewport:
    if re.fullmatch(r"\d+x\d+", device):
        return Viewport.from_string(device)
    presets: Dict[str, str] = {
        "desktop-1366x768": "1366x768",
        "desktop-1440x900": "1440x900",
        "desktop-1920x1080": "1920x1080",
    }
    preset = presets.get(device)
    if preset:
        return Viewport.from_string(preset)
    if '-' in device:
        candidate = device.split('-', 1)[-1]
        if re.fullmatch(r"\d+x\d+", candidate):
            return Viewport.from_string(candidate)
    raise ConfigError(f"Unknown device preset '{device}'")
