"""AnimeTosho NEW v1 JSON API; exact AniDB ID search before title fallback."""
import asyncio
import os
import httpx
from ..domain import ProviderStatus, ProviderResult, Release
from .base import HttpProvider
from .normalization import normalize_release

class AnimeToshoProvider(HttpProvider):
    name = "animetosho_new"
    BASE = "https://feed.animetosho.net"
    MAX_PAGES = 5
    MAX_DETAIL_REQUESTS = 30

    async def _json(self, url, *, params=None):
        response = await self.client.get(url, params=params,
            headers={"Accept": "application/json"})
        if response.status_code == 429:
            return response, None
        if response.status_code in (404, 410):
            return response, None
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, dict) and payload.get("ok") is False:
            raise ValueError("AnimeTosho API returned an error envelope")
        return response, payload.get("data") if isinstance(payload, dict) and "data" in payload else payload

    async def search(self, query: str, *, limit: int = 30, anidb_aid: int | None = None,
                     **options) -> ProviderResult:
        if not query.strip() and anidb_aid is None:
            return ProviderResult(self.name, ProviderStatus.ERROR, error="AniDB ID or title query required")
        if anidb_aid is not None and (type(anidb_aid) is not int or anidb_aid <= 0):
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Invalid AniDB anime ID")
        api = os.getenv("ANIMETOSHO_V1_URL", self.BASE + "/json/v1").strip().rstrip("/")
        if not api.startswith("https://"):
            return ProviderResult(self.name, ProviderStatus.DISABLED,
                error="AnimeTosho disabled: HTTPS API endpoint required")
        rows, warnings = [], []
        detail_api = api.split("/json/v1", 1)[0] + "/json"
        try:
            if anidb_aid is not None:
                # Identity-first path: provider-native AniDB anime ID, never title-scoped.
                for page in range(self.MAX_PAGES):
                    response, data = await self._json(
                        f"{api}/series/anidb/{anidb_aid}",
                        params={"limit": 100, "offset": page * 100})
                    if response.status_code == 429:
                        return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                            retry_after_seconds=self._retry_after(response), warnings=warnings)
                    if response.status_code in (404, 410):
                        return ProviderResult(self.name, ProviderStatus.DISABLED,
                            error="AnimeTosho NEW AniDB series endpoint returned 404")
                    if not isinstance(data, dict) or not isinstance(data.get("releases", []), list):
                        return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA,
                            error="Invalid AnimeTosho series response")
                    page_rows = data.get("releases", [])
                    rows.extend(page_rows)
                    if len(page_rows) < 100:
                        break
                else:
                    warnings.append("AniDB series pagination safety limit reached.")
            else:
                # Candidate-only fallback. API title search cannot prove identity.
                response, data = await self._json(f"{api}/search",
                    params={"q": query[:180], "limit": min(max(limit, 1), 100)})
                if response.status_code == 429:
                    return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                        retry_after_seconds=self._retry_after(response))
                if response.status_code in (404, 410):
                    return ProviderResult(self.name, ProviderStatus.DISABLED,
                        error="AnimeTosho NEW search endpoint returned 404")
                if not isinstance(data, list):
                    return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA,
                        error="Invalid AnimeTosho search response")
                rows = data
                warnings.append("Title-only fallback: identity is unverified.")
        except httpx.HTTPStatusError as exc:
            status = ProviderStatus.DISABLED if exc.response.status_code >= 500 else ProviderStatus.UNAVAILABLE
            return ProviderResult(self.name, status,
                error=f"AnimeTosho NEW HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError):
            return ProviderResult(self.name, ProviderStatus.DISABLED,
                error="AnimeTosho NEW disabled: server or API did not respond")
        if not isinstance(rows, list):
            return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA,
                error="AnimeTosho release list is not an array")
        releases = []
        for row in rows[:max(1, min(limit * 5, 500))]:
            release = self._release(row)
            if release is not None:
                releases.append(release)
        # Fetch file manifests for a bounded number of multi-file/batch releases.
        details = [
            r for r in releases
            if r.provider_ids.get("torrent_id") is not None
            and (
                r.is_batch
                or (not r.episodes and (r.season_number is not None or anidb_aid is not None))
            )
        ]
        # Keep provider detail traffic bounded, but cover realistic season-pack result sets.
        details.sort(key=lambda r: (not bool(r.info_hash), r.title.casefold()))
        semaphore = asyncio.Semaphore(3)
        detail_warnings = []
        async def enrich(release):
            async with semaphore:
                try:
                    detail_params = ({"show": "torrent", "btih": release.info_hash}
                        if release.info_hash else {"show": "torrent", "id": release.provider_ids["torrent_id"]})
                    detail_response, data = await asyncio.wait_for(self._json(detail_api, params=detail_params), timeout=5.0)
                    if detail_response.status_code == 429:
                        detail_warnings.append(f"Manifest rate-limited for release {release.provider_ids['torrent_id']}")
                        return
                    if (detail_response.status_code in (404, 410) or
                            not isinstance(data, dict) or not isinstance(data.get("files"), list)):
                        # Older mirrors may only resolve the provider-native numeric ID.
                        if release.provider_ids.get("torrent_id") is not None and "btih" in detail_params:
                            detail_response, data = await asyncio.wait_for(self._json(detail_api,
                                params={"show": "torrent", "id": release.provider_ids["torrent_id"]}), timeout=5.0)
                        if detail_response.status_code in (404, 410):
                            detail_warnings.append(f"Manifest endpoint disabled for release {release.provider_ids['torrent_id']}")
                            return
                    if detail_response.status_code == 429:
                        detail_warnings.append(f"Manifest rate-limited for release {release.provider_ids['torrent_id']}")
                        return
                except (httpx.HTTPError, ValueError, asyncio.TimeoutError):
                    detail_warnings.append(f"Manifest unavailable for release {release.provider_ids['torrent_id']}")
                    return
            if isinstance(data, dict):
                raw_files = data.get("files")
                if isinstance(raw_files, list):
                    detail_row = dict(release.external_ids.get("raw") or {})
                    detail_row["files"] = raw_files
                    normalized_manifest = normalize_release(self.name, detail_row)
                    if normalized_manifest is None or not normalized_manifest.files:
                        detail_warnings.append(f"Manifest response invalid for release {release.provider_ids['torrent_id']}")
                        return
                    release.files = normalized_manifest.files
                    # The detail manifest, not a title keyword or file_count,
                    # confirms a multi-video batch.
                    release.is_batch = release.is_batch or normalized_manifest.is_batch
                    if release.season_number is None:
                        release.season_number = normalized_manifest.season_number
                    if not release.episodes and normalized_manifest.episodes:
                        release.episodes = list(normalized_manifest.episodes)
                    release.external_ids["manifest_declared_file_count"] = len(raw_files)
                    release.external_ids["batch_classification_evidence"] = normalized_manifest.external_ids.get("batch_classification_evidence")
                    release.external_ids["detail_enriched"] = True
                else:
                    detail_warnings.append(f"Manifest response invalid for release {release.provider_ids['torrent_id']}")
        await asyncio.gather(*(enrich(r) for r in details[:self.MAX_DETAIL_REQUESTS]))
        warnings.extend(detail_warnings)
        if len(details) > self.MAX_DETAIL_REQUESTS:
            warnings.append("Manifest detail request cap reached; some batch manifests remain unavailable.")
        if anidb_aid is None:
            warnings.append("No AniDB native ID was available; results remain unverified.")
        status = ProviderStatus.PARTIAL if warnings and releases else (
            ProviderStatus.OK if releases else ProviderStatus.EMPTY)
        return ProviderResult(self.name, status, releases, warnings=warnings)

    @staticmethod
    def _release(row):
        if not isinstance(row, dict) or not isinstance(row.get("title"), str):
            return None
        series = row.get("series") if isinstance(row.get("series"), dict) else {}
        aid, eid, episode = series.get("anidb_aid"), series.get("anidb_eid"), series.get("episode_number")
        for value in (aid, eid, episode):
            if value is not None and (type(value) is not int or value <= 0):
                return None
        # AnimeTosho NEW's torrent_url is the downloadable .torrent endpoint,
        # not the human-facing release page. Keep it in the download field so
        # normalize_release cannot mistake it for the source page.
        normalized_row = dict(row)
        if row.get("torrent_url"):
            normalized_row["torrent_file_url"] = row["torrent_url"]
        parsed = normalize_release("animetosho_new", normalized_row)
        if parsed is None:
            return None
        size = row.get("size_bytes", row.get("total_size", 0))
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            size = 0
        def count(key):
            value = row.get(key, 0)
            return value if type(value) is int and value >= 0 else 0
        is_batch = row.get("is_batch") is True or parsed.is_batch
        return Release(provider="animetosho_new", title=row["title"], size_bytes=size,
            release_kind=parsed.release_kind,
            season_number=parsed.season_number,
            episode_type=parsed.episode_type,
            seeders=count("seeders"), leechers=count("leechers"), is_batch=is_batch,
            episodes=[episode] if episode is not None else list(parsed.episodes),
            info_hash=str(row.get("info_hash") or "").lower(),
            magnet=parsed.magnet,
            torrent_file_url=parsed.torrent_file_url,
            page_url=parsed.page_url,
            source_urls=list(parsed.source_urls),
            external_ids={"raw": row, "raw_anidb_aid": aid, "raw_anidb_eid": eid},
            provider_ids={"torrent_id": row.get("id"), "anidb_aid": aid, "anidb_eid": eid})


class AnimeToshoLegacyProvider(HttpProvider):
    """Read-only adapter for the original AnimeTosho archive feed (.org).

    The old service stopped ingesting new torrents in May 2026. Its JSON feed
    is still queried independently so archived records remain discoverable
    while the upstream archive/feed remains reachable.
    """
    name = "animetosho"

    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Archive search query required")
        try:
            response = await self.client.get(
                "https://feed.animetosho.org/json",
                params={"q": query[:180]},
                headers={"Accept": "application/json"},
            )
            if response.status_code in (404, 410):
                return ProviderResult(
                    self.name, ProviderStatus.DISABLED,
                    error="Original AnimeTosho archive feed is no longer available",
                    warnings=["Archive provider is retained; no new torrents have been ingested since 2026-05-09."],
                )
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                                      retry_after_seconds=self._retry_after(response))
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
                                  error=f"Legacy AnimeTosho HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError):
            return ProviderResult(
                self.name, ProviderStatus.UNAVAILABLE,
                error="Legacy AnimeTosho archive feed could not be reached",
                warnings=["The archived feed is separate from AnimeTosho NEW."],
            )
        if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
            return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA,
                                  error="Expected the legacy AnimeTosho JSON feed array")
        releases = []
        for row in payload[:max(1, min(int(limit) * 5, 500))]:
            normalized = dict(row)
            normalized.setdefault("magnet", row.get("magnet_uri"))
            normalized.setdefault("filesize", row.get("total_size"))
            normalized.setdefault("url", row.get("link"))
            release = normalize_release(self.name, normalized)
            if release is not None:
                releases.append(release)
        return ProviderResult(
            self.name, ProviderStatus.OK if releases else ProviderStatus.EMPTY,
            items=releases,
            warnings=["Archived records only; AnimeTosho stopped ingesting new torrents in May 2026."],
        )
