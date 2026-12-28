"""Tokyo Toshokan search with bounded documented-site fallbacks.

No Cloudflare bypass, credential harvesting, or guessed JSON API is used.
Search pages/RSS are candidates only; title hits never verify anime identity.
"""
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlparse, parse_qs
import re
import httpx
from ..domain import ProviderStatus, ProviderResult, Release
from .base import HttpProvider

class _Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            a = dict(attrs)
            href, title = a.get("href"), (a.get("title") or "")
            if href: self.links.append((href, title))

class TokyoToshoProvider(HttpProvider):
    name = "tokyotosho"
    HOSTS = ("https://www.tokyotosho.info", "https://www.tokyotosho.se",
             "https://www.tokyo-tosho.net")

    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Search query required")
        attempts, errors = [], []
        for base in self.HOSTS:
            routes = ("/rss.php?filter=1&terms=" + quote(query[:160]),
                      "/rss.php?terms=" + quote(query[:160]),
                      "/search.php?terms=" + quote(query[:160]))
            for route in routes:
                url = base + route; attempts.append(url)
                try:
                    response = await self.client.get(url, headers={"Accept":"application/rss+xml, application/atom+xml, text/html"})
                    if response.status_code in (403, 429, 503):
                        errors.append(f"HTTP {response.status_code}"); continue
                    if response.status_code == 404:
                        errors.append("HTTP 404"); continue
                    response.raise_for_status()
                    body = response.text
                    releases = self._parse(body, str(response.url), limit)
                    if releases:
                        return ProviderResult(self.name, ProviderStatus.PARTIAL, releases,
                            warnings=["TokyoTosho title-search results are unverified; no native AniList crosswalk.",
                                      f"Successful route: {route}", f"Fallback attempts: {len(attempts)-1}"])
                    errors.append("No recognized RSS/HTML results")
                except (httpx.HTTPError, ValueError):
                    errors.append("Connection or parsing failure")
        return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
            error="TokyoTosho unavailable or no supported response after fallback attempts",
            warnings=[f"Checked {len(attempts)} routes across {len(self.HOSTS)} hostnames.",
                      "Provider marked unavailable; remaining providers continue normally."])

    @staticmethod
    def _parse(body, page_url, limit):
        releases = []
        # RSS/Atom XML is handled without an additional dependency.
        if body.lstrip().startswith("<?xml") or "<rss" in body[:500].lower() or "<feed" in body[:500].lower():
            import xml.etree.ElementTree as ET
            try:
                root = ET.fromstring(body)
                for item in root.iter():
                    if item.tag.rsplit("}",1)[-1] not in ("item", "entry"): continue
                    values = {c.tag.rsplit("}",1)[-1]: (c.text or "").strip() for c in item}
                    title = values.get("title")
                    link = values.get("link") or ""
                    if title:
                        releases.append(Release(provider="tokyotosho", title=title, size_bytes=0,
                            page_url=urljoin(page_url, link), external_ids={"raw": values}))
            except ET.ParseError:
                return []
        else:
            parser = _Links(); parser.feed(body)
            for href, title_attr in parser.links:
                full = urljoin(page_url, href)
                parsed = urlparse(full)
                if not re.search(r"(?:details|view|torrent)\\.php", parsed.path, re.I): continue
                title = title_attr or parse_qs(parsed.query).get("title", [""])[0]
                if not title: continue
                releases.append(Release(provider="tokyotosho", title=title, size_bytes=0,
                    page_url=full, external_ids={"raw": {"href": href, "title": title}}))
        unique, seen = [], set()
        for item in releases:
            key = item.page_url or item.title
            if key not in seen: seen.add(key); unique.append(item)
        return unique[:max(1, min(limit, 100))]
