"""Site navigation heuristics for Snapomo."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Set
from urllib.parse import urlparse

from playwright.async_api import Page

from .config import LimitsConfig, SiteConfig
from .models import PageVisit
from .utils import is_internal_link, normalize_url, should_skip_link


@dataclass(slots=True)
class NavigationState:
    visited: Set[str] = field(default_factory=set)
    queued: Set[str] = field(default_factory=set)
    discovered: int = 0


class Navigator:
    HEADER_JS = """
    () => {
      const selectors = ['header a', 'nav a', '[role="navigation"] a'];
      const items = [];
      const seen = new Set();
      for (const selector of selectors) {
        document.querySelectorAll(selector).forEach((el) => {
          if (!(el instanceof HTMLAnchorElement)) return;
          const href = el.href || '';
          if (!href || seen.has(href)) return;
          seen.add(href);
          items.push({ href, text: el.innerText || '' });
        });
      }
      return items;
    }
    """

    FOOTER_JS = """
    () => {
      const items = [];
      const seen = new Set();
      document.querySelectorAll('footer a').forEach((el) => {
        if (!(el instanceof HTMLAnchorElement)) return;
        const href = el.href || '';
        if (!href || seen.has(href)) return;
        seen.add(href);
        items.push({ href, text: el.innerText || '' });
      });
      return items;
    }
    """

    BODY_JS = """
    () => {
      const items = [];
      document.querySelectorAll('main a, article a, section a').forEach((el) => {
        if (!(el instanceof HTMLAnchorElement)) return;
        const href = el.href || '';
        if (!href) return;
        items.push({ href, text: el.innerText || '' });
      });
      return items;
    }
    """

    HERO_JS = """
    () => {
      const anchors = Array.from(document.querySelectorAll('a[href]'));
      const items = [];
      const seen = new Set();
      for (const el of anchors) {
        if (!(el instanceof HTMLAnchorElement)) continue;
        const href = el.href || '';
        if (!href || seen.has(href)) continue;
        const rect = el.getBoundingClientRect();
        if (!rect || rect.width === 0 || rect.height === 0) continue;
        if (rect.top > window.innerHeight * 1.5) break;
        seen.add(href);
        items.push({ href, text: el.innerText || '' });
        if (items.length >= 20) break;
      }
      return items;
    }
    """

    def __init__(self, site: SiteConfig, limits: LimitsConfig) -> None:
        self.site = site
        self.limits = limits
        self.state = NavigationState()
        self.origin = site.url

    async def collect_primary_queue(self, page: Page) -> List[PageVisit]:
        header_links = await self._safe_collect(page, self.HEADER_JS)
        footer_links = await self._safe_collect(page, self.FOOTER_JS)
        queue: List[PageVisit] = []
        hero_links = await self._safe_collect(page, self.HERO_JS)
        queue.extend(self._filter_links(hero_links, depth=1, limit=self.limits.header_links))
        queue.extend(self._filter_links(header_links, depth=1, limit=self.limits.header_links))
        queue.extend(self._filter_links(footer_links, depth=1, limit=self.limits.footer_links))
        return queue

    async def collect_secondary_links(self, page: Page, current_depth: int) -> List[PageVisit]:
        if current_depth >= self.limits.max_depth:
            return []
        body_links = await self._safe_collect(page, self.BODY_JS)
        return self._filter_links(body_links, depth=current_depth + 1, limit=self.limits.max_pages)

    async def _safe_collect(self, page: Page, script: str) -> List[dict]:
        try:
            return await page.evaluate(script)
        except Exception:
            return []

    def mark_visited(self, url: str) -> None:
        normalized = normalize_url(url)
        self.state.visited.add(normalized)

    def _filter_links(self, raw_links: Iterable[dict], depth: int, limit: int) -> List[PageVisit]:
        items: List[PageVisit] = []
        for entry in raw_links:
            href = entry.get("href") or ""
            if not href:
                continue
            normalized = normalize_url(href)
            if normalized in self.state.visited or normalized in self.state.queued:
                continue
            if not is_internal_link(normalized, self.origin):
                continue
            if should_skip_link(normalized, self.site.ignore_patterns):
                continue
            path = urlparse(normalized).path or "/"
            self.state.discovered += 1
            self.state.queued.add(normalized)
            role = "main" if depth == 0 else "page"
            items.append(PageVisit(url=normalized, path=path, depth=depth, role=role))
            if len(items) >= limit:
                break
        return items
