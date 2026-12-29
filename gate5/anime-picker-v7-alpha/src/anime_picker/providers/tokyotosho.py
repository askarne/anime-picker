"""Tokyo Toshokan search with bounded RSS/HTML fallbacks; no access-control bypass."""
import asyncio
from html.parser import HTMLParser
from html import unescape
from urllib.parse import quote, urljoin, urlparse, parse_qs, urlencode, urlunparse
import re
import httpx
from ..domain import ProviderStatus, ProviderResult, Release, ReleaseKind
from .normalization import normalize_release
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

class _DetailPage(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []; self.magnets = []
    def handle_data(self, data):
        if data.strip(): self.parts.append(data.strip())
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href", "")
            if href.startswith("magnet:?"): self.magnets.append(href)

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
            # Use the documented Anime category listing only. Do not mutate a
            # global RSS feed with an undocumented "terms" parameter: that was
            # returning unrelated manga/doujin releases for anime queries.
            for route in ("/?cat=1",):
                url = base + route
                attempts.append(url)
                try:
                    response = await self.client.get(
                        url,
                        headers={"Accept": "text/html, application/rss+xml, application/atom+xml"},
                    )
                    if response.status_code == 429:
                        return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                            retry_after_seconds=self._retry_after(response))
                    if response.status_code == 403:
                        return ProviderResult(self.name, ProviderStatus.DISABLED,
                            error="TokyoTosho access blocked (HTTP 403)",
                            warnings=["Provider disabled; no access-control bypass attempted."])
                    if response.status_code in (404, 410, 503):
                        continue
                    response.raise_for_status()
                    saw_success = True
                    listed = self._parse(response.text, str(response.url), limit * 3)
                    matched = [item for item in listed if self._matches_query(item.title, query)]
                    if not matched:
                        continue
                    detail_warnings = await self._enrich_details(matched[:min(limit, 30)])
                    # A listing title alone is not a usable torrent result.
                    # Keep only records whose detail page supplied a real size.
                    verified = [
                        item for item in matched
                        if item.size_bytes > 0
                        and item.release_kind in {ReleaseKind.WEB, ReleaseKind.BLURAY}
                        and (item.episodes or item.season_number is not None or item.is_batch)
                    ]
                    if verified:
                        return ProviderResult(
                            self.name, ProviderStatus.PARTIAL, verified[:limit],
                            warnings=[
                                "TokyoTosho Anime-category results; title match is not an AniList identity proof.",
                                f"Matched {len(matched)} category entries; {len(verified)} had usable detail metadata.",
                            ] + detail_warnings,
                        )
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
    def _matches_query(title: str, query: str) -> bool:
        tokens = {
            token.casefold()
            for token in re.findall(r"[A-Za-z0-9]+", query)
            if len(token) >= 2
        }
        title_tokens = {
            token.casefold()
            for token in re.findall(r"[A-Za-z0-9]+", title)
        }
        return bool(tokens) and tokens.issubset(title_tokens)

    async def _enrich_details(self, releases):
        warnings = []
        semaphore = asyncio.Semaphore(4)
        allowed_hosts = {urlparse(host).hostname for host in self.HOSTS}

        async def enrich(release):
            parsed = urlparse(release.page_url or "")
            if parsed.hostname not in allowed_hosts or not parsed.path.endswith("details.php"):
                return
            async with semaphore:
                try:
                    response = await asyncio.wait_for(self.client.get(release.page_url, headers={"Accept": "text/html"}), timeout=4.0)
                    if response.status_code in (403, 404, 429, 503):
                        warnings.append(f"TokyoTosho details unavailable for {release.title} (HTTP {response.status_code})")
                        return
                    response.raise_for_status()
                except (httpx.HTTPError, asyncio.TimeoutError):
                    warnings.append(f"TokyoTosho details request failed for {release.title}")
                    return
            page = _DetailPage()
            page.feed(response.text)
            body = " ".join(page.parts)
            title_match = re.search(r"Torrent Name:\s*(.+?)\s+(?:Date Submitted:|Torrent Number:|Filesize:)", body, re.I)
            if title_match:
                release.title = title_match.group(1).strip()
            size_match = re.search(r"Filesize:\s*([0-9]+(?:\.[0-9]+)?)\s*(B|KB|MB|GB|TB|KiB|MiB|GiB|TiB)", body, re.I)
            if size_match:
                amount, unit = float(size_match.group(1)), size_match.group(2).upper()
                factors = {"B": 1, "KB": 1000, "MB": 1000**2, "GB": 1000**3, "TB": 1000**4,
                           "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4}
                release.size_bytes = int(amount * factors[unit])
            hash_match = re.search(r"BT Info Hash(?:\s*\(SHA\))?:\s*([0-9a-f]{40})", body, re.I)
            if hash_match:
                release.info_hash = hash_match.group(1).lower()
            seed_match = re.search(r"Seeders:\s*(\d+)", body, re.I)
            leech_match = re.search(r"Leechers:\s*(\d+)", body, re.I)
            if seed_match: release.seeders = int(seed_match.group(1))
            if leech_match: release.leechers = int(leech_match.group(1))
            if page.magnets: release.magnet = page.magnets[0]
            # Re-run the shared release classifier on the detail-page title.
            # TokyoTosho listing entries otherwise remain OTHER and can leak
            # non-video ZIP/artbook uploads into anime result diagnostics.
            normalized = normalize_release(self.name, {
                "title": release.title,
                "size_bytes": release.size_bytes,
                "info_hash": release.info_hash,
                "magnet": release.magnet,
                "page_url": release.page_url,
            })
            if normalized is not None:
                release.release_kind = normalized.release_kind
                release.season_number = normalized.season_number
                release.episode_type = normalized.episode_type
                release.episodes = list(normalized.episodes)
                release.is_batch = normalized.is_batch

        await asyncio.gather(*(enrich(release) for release in releases))
        return warnings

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
                if not re.search(r"details\.php$", parsed.path, re.I): continue
                title = title or parse_qs(parsed.query).get("title", [""])[0]
                if title:
                    releases.append(Release(provider="tokyotosho", title=title, size_bytes=0,
                        page_url=full, external_ids={"raw": {"href": href, "title": title}}))
        unique, seen = [], set()
        for item in releases:
            key = item.page_url or item.title
            if key not in seen: seen.add(key); unique.append(item)
        return unique[:max(1, min(limit, 100))]
