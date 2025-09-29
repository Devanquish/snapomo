"""Utility helpers."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import urlparse, urlunparse

IGNORE_PATTERNS = ("login", "signin", "sign-in", "sign_in", "subscribe", "policy", "terms")


def current_run_date() -> date:
    return datetime.now(timezone.utc).date()


def slugify_url(url: str) -> str:
    parsed = urlparse(url)
    hostname = parsed.hostname or "site"
    slug = re.sub(r"[^a-z0-9]+", "-", hostname.lower()).strip("-")
    return slug or "site"


def safe_filename(name: str) -> str:
    name = name.lower()
    name = re.sub(r"[^a-z0-9]+", "_", name)
    return name.strip("_")


def normalize_url(url: str) -> str:
    parsed = urlparse(url)
    query = "&".join(sorted(filter(None, parsed.query.split("&"))))
    normalized = parsed._replace(query=query, fragment="")
    return urlunparse(normalized)


def is_internal_link(url: str, origin: str) -> bool:
    target_host = urlparse(url).hostname or ""
    origin_host = urlparse(origin).hostname or ""
    return _normalize_host(target_host) == _normalize_host(origin_host)


def _normalize_host(host: str) -> str:
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def should_skip_link(url: str, patterns: Iterable[str]) -> bool:
    lowered = url.lower()
    if any(part in lowered for part in IGNORE_PATTERNS):
        return True
    for pattern in patterns:
        if pattern.lower() in lowered:
            return True
    return False


def ensure_even(value: int) -> int:
    return value if value % 2 == 0 else value + 1


def find_ffmpeg() -> Optional[str]:
    from shutil import which

    return which("ffmpeg")
