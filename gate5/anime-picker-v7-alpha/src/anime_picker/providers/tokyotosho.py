"""Tokyo Toshokan search with bounded RSS/HTML fallbacks; no access-control bypass."""
from html.parser import HTMLParser
from html import unescape
from urllib.parse import quote, urljoin, urlparse, parse_qs
import re
import httpx
from ..domain import ProviderStatus, ProviderResult, Release
from .base import HttpProvider

class _Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self._anchor = None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag.lower() == "a":
            self._anchor = [a.get("href"), a.get("title") or ""]
        elif tag.lower() == "link" and "rss" in (a.get("type", "") + a.get("rel", "")).casefold():
            if a.get("href"): self.links.append((a["href"], a.get("title") or ""))
    def handle_data(self, data):
        if self._anchor is not None and data.strip():
            self._anchor[1] += data.strip() + " "
    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._anchor is not None:
            href, title = self._anchor
            if href: self.links.append((href, title.strip()))
            self._anchor = None

class TokyoToshoProvider(HttpProvider):
    name = "tokyotosho"
    HOSTS = ("https://www.tokyotosho.info", "https://www.tokyotosho.se",
             "https://www.tokyo-tosho.net")

    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Search query required")
        attempts = []
        saw_success = False
        for base in self.HOSTS:
            # Strategy 1: discover RSS/Atom feed from the homepage.
            try:
                home = await self.client.get(base + "/")
                if home.status_code == 200:
                    discovered = re.findall(r"<link\b(?=[^>]*(?:rss|atom))[^>]*href=['\"]([^'\"]+)", home.text, re.I)
                    for feed_url in discovered:
                        feed_url = urljoin(base + "/", unescape(feed_url))
                        attempts.append(feed_url)
                        try:
                            feed = await self.client.get(feed_url)
                            if feed.status_code == 200:
                                found = self._parse(feed.text, str(feed.url), limit)
                                if found:
                                    return ProviderResult(self.name, ProviderStatus.PARTIAL, found,
                                        warnings=["RSS autodiscovery results are title candidates, not identity proof."])
                        except httpx.HTTPError:
                            pass
            except httpx.HTTPError:
                pass
            # Strategies 2-4: known RSS filters and the HTML search page.
            routes = ("/rss.php?filter=1&terms=" + quote(query[:160]),
                      "/rss.php?terms=" + quote(query[:160]),
                      "/search.php?terms=" + quote(query[:160]))
            for route in routes:
                url = base + route; attempts.append(url)
                try:
                    response = await self.client.get(url, headers={"Accept":"application/rss+xml, application/atom+xml, text/html"})
                    if response.status_code == 429:
                        return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                            retry_after_seconds=self._retry_after(response))
                    if response.status_code == 403:
                        return ProviderResult(self.name, ProviderStatus.DISABLED,
                            error="TokyoTosho access blocked (HTTP 403)",
                            warnings=["Provider disabled for this search; no access-control bypass attempted."])
                    if response.status_code in (503, 404):
                        continue
                    response.raise_for_status()
                    saw_success = True
                    releases = self._parse(response.text, str(response.url), limit)
                    if releases:
                        return ProviderResult(self.name, ProviderStatus.PARTIAL, releases,
                            warnings=["TokyoTosho title-search results are unverified; no native AniList crosswalk.",
                                      f"Successful route: {route}", f"Fallback attempts: {len(attempts)-1}"])
                except (httpx.HTTPError, ValueError):
                    continue
        if saw_success:
            return ProviderResult(self.name, ProviderStatus.EMPTY,
                warnings=["TokyoTosho responded, but no matching releases were parsed.",
                          f"Checked {len(attempts)} fallback routes across {len(self.HOSTS)} hostname variants."])
        return ProviderResult(self.name, ProviderStatus.DISABLED,
            error="TokyoTosho disabled: server or supported endpoints unavailable after fallback attempts",
            warnings=[f"Checked {len(attempts)} routes across {len(self.HOSTS)} hostname variants.",
                      "Provider marked unavailable; remaining providers continue normally."])

    @staticmethod
    def _parse(body, page_url, limit):
        releases = []
        if body.lstrip().startswith("<?xml") or "<rss" in body[:500].lower() or "<feed" in body[:500].lower():
            import xml.etree.ElementTree as ET
            try:
                root = ET.fromstring(body)
                for item in root.iter():
                    if item.tag.rsplit("}",1)[-1] not in ("item", "entry"): continue
                    values = {c.tag.rsplit("}",1)[-1]: (c.text or "").strip() for c in item}
                    title, link = values.get("title"), values.get("link") or ""
                    if title:
                        releases.append(Release(provider="tokyotosho", title=title, size_bytes=0,
                            page_url=urljoin(page_url, link), external_ids={"raw": values}))
            except ET.ParseError:
                return []
        else:
            parser = _Links(); parser.feed(body)
            for href, title in parser.links:
                full = urljoin(page_url, href)
                parsed = urlparse(full)
                if not re.search(r"(?:details|view|torrent)\.php", parsed.path, re.I): continue
                title = title or parse_qs(parsed.query).get("title", [""])[0]
                if title:
                    releases.append(Release(provider="tokyotosho", title=title, size_bytes=0,
                        page_url=full, external_ids={"raw": {"href": href, "title": title}}))
        unique, seen = [], set()
        for item in releases:
            key = item.page_url or item.title
            if key not in seen: seen.add(key); unique.append(item)
        return unique[:max(1, min(limit, 100))]
