"""AnimeTosho.xyz successor adapter with JSON and Newznab fallbacks."""
import os
import xml.etree.ElementTree as ET
import httpx
from ..domain import ProviderStatus, ProviderResult, Release
from .base import HttpProvider

class AnimeToshoProvider(HttpProvider):
    name = "animetosho"
    BASE = "https://feed.animetosho.xyz"

    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Query required")
        base = os.getenv("ANIMETOSHO_FEED_BASE", self.BASE).strip().rstrip("/")
        if not base.startswith("https://"):
            return ProviderResult(self.name, ProviderStatus.DISABLED,
                error="AnimeTosho feed disabled: HTTPS endpoint required")
        attempts = (
            ("/feed/json", {"q": query[:200]}),
            ("/api/newznab", {"t": "search", "cat": "5070", "extended": "1", "q": query[:160]}),
            ("/api", {"t": "search", "cat": "5070", "extended": "1", "q": query[:160]}),
            ("/json/v1/shiru", {"q": query[:160]}),
        )
        failures, saw_server = [], False
        for path, params in attempts:
            try:
                response = await self.client.get(base + path, params=params,
                    headers={"Accept": "application/json, application/xml, text/xml"})
                if response.status_code == 429:
                    return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                        retry_after_seconds=self._retry_after(response))
                if response.status_code in (401, 403):
                    return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED,
                        error=f"AnimeTosho successor rejected request (HTTP {response.status_code})")
                if response.status_code in (404, 410):
                    failures.append(response.status_code)
                    continue
                response.raise_for_status()
                saw_server = True
                releases = self._parse(response, limit)
                if releases:
                    return ProviderResult(self.name, ProviderStatus.PARTIAL, releases,
                        warnings=["AnimeTosho.xyz successor/archive; results are title candidates, not identity proof.",
                                  f"Matched fallback endpoint {path}. Verify season and episode before file binding."])
                failures.append("empty or unrecognized response")
            except (httpx.HTTPError, ValueError, ET.ParseError):
                failures.append("connection or schema failure")
        if failures and all(x in (404, 410) for x in failures):
            return ProviderResult(self.name, ProviderStatus.DISABLED,
                error="All known AnimeTosho.xyz feed endpoints returned 404/410",
                warnings=["Source disabled for this search; remaining providers continue."])
        return ProviderResult(self.name, ProviderStatus.UNAVAILABLE if not saw_server else ProviderStatus.INVALID_SCHEMA,
            error="AnimeTosho.xyz endpoints unavailable or returned no supported schema",
            warnings=[f"Tried {len(attempts)} documented/known endpoint patterns; source was not used."])

    @staticmethod
    def _parse(response, limit):
        ctype = response.headers.get("content-type", "").casefold()
        body = response.text
        rows = []
        if "json" in ctype or body.lstrip().startswith(("[", "{")):
            payload = response.json()
            if isinstance(payload, dict):
                payload = payload.get("items", payload.get("results", payload.get("data", [])))
            if not isinstance(payload, list):
                return []
            for row in payload:
                if not isinstance(row, dict) or not isinstance(row.get("title"), str):
                    continue
                def integer(*keys):
                    for key in keys:
                        value = row.get(key)
                        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                            return value
                    return 0
                rows.append(Release(provider="animetosho", title=row["title"],
                    size_bytes=integer("total_size", "size"), seeders=integer("seeders"),
                    leechers=integer("leechers"),
                    magnet=str(row.get("magnet_uri") or row.get("magnet") or ""),
                    page_url=str(row.get("link") or ""), info_hash=str(row.get("info_hash") or ""),
                    external_ids={"raw": row}))
        else:
            root = ET.fromstring(body)
            for item in root.iter():
                if item.tag.rsplit("}", 1)[-1] != "item":
                    continue
                title = item.findtext("title") or ""
                link = item.findtext("link") or ""
                attrs = {node.attrib.get("name"): node.attrib.get("value")
                         for node in item.iter() if node.tag.rsplit("}", 1)[-1] == "attr"}
                if not title:
                    continue
                def num(key):
                    try: return max(0, int(attrs.get(key, "0")))
                    except (TypeError, ValueError): return 0
                rows.append(Release(provider="animetosho", title=title,
                    size_bytes=num("size"), seeders=num("seeders"), leechers=num("leechers"),
                    magnet=link if link.startswith("magnet:") else "",
                    page_url="" if link.startswith("magnet:") else link,
                    external_ids={"raw": attrs}))
        unique, seen = [], set()
        for row in rows:
            key = row.info_hash or row.magnet or row.page_url or row.title
            if key not in seen:
                seen.add(key); unique.append(row)
        return unique[:max(1, min(limit, 100))]
