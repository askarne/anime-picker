"""AniRena API adapter.

The permanent API key is exchanged for a short-lived bearer token. Search is
read-only and uses the documented POST /api/v1/torrents/search contract.
"""
from __future__ import annotations

import httpx
import re

from ..domain import ProviderResult, ProviderStatus
from .base import HttpProvider
from .normalization import normalize_release, invalid_result

_SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(B|KB|MB|GB|TB|KIB|MIB|GIB|TIB)\s*$", re.I)
_SIZE_FACTORS = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3, "TB": 1024**4,
                 "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4}


def _size_fmt_bytes(value) -> int:
    if not isinstance(value, str):
        return 0
    match = _SIZE_RE.match(value)
    if not match:
        return 0
    return max(0, int(float(match.group(1)) * _SIZE_FACTORS[match.group(2).upper()]))


class AniRenaProvider(HttpProvider):
    name = "anirena"
    BASE = "https://www.anirena.com/api/v1"

    def __init__(self, *args, api_key: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self.api_key = api_key.strip()
        self._token = ""
        self._token_expires_at = 0.0

    async def _authenticate(self) -> str | None:
        if not self.api_key:
            return None
        try:
            response = await self.client.post(
                self.BASE + "/auth/token",
                headers={"Authorization": "ApiKey " + self.api_key},
            )
            if response.status_code in (401, 403):
                return None
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return None
        token = payload.get("token") if isinstance(payload, dict) else None
        if not isinstance(token, str) or not token.strip():
            return None
        self._token = token.strip()
        expires = payload.get("expires_in", 3600)
        try:
            lifetime = max(60, min(int(expires), 3600))
        except (TypeError, ValueError):
            lifetime = 3600
        import time
        self._token_expires_at = time.monotonic() + lifetime - 30
        return self._token

    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Search query required")
        if not self.api_key:
            return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED,
                                  error="ANIRENA_API_KEY is not configured")
        import time
        token = self._token if self._token and time.monotonic() < self._token_expires_at else None
        if token is None:
            token = await self._authenticate()
        if token is None:
            return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED,
                                  error="AniRena API key authentication failed")
        body = {"q": query[:200], "category": "anime",
                "per_page": min(max(int(limit), 1), 100)}
        try:
            response = await self.client.post(
                self.BASE + "/torrents/search", json=body,
                headers={"Authorization": "Bearer " + token},
            )
            if response.status_code == 401:
                # Tokens can be rotated server-side. Mint one fresh token and retry once.
                token = await self._authenticate()
                if token is None:
                    return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED,
                                          error="AniRena bearer token expired or was rejected")
                response = await self.client.post(
                    self.BASE + "/torrents/search", json=body,
                    headers={"Authorization": "Bearer " + token},
                )
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                                      retry_after_seconds=self._retry_after(response))
            if response.status_code in (401, 403):
                return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED,
                                      error=f"AniRena HTTP {response.status_code}")
            response.raise_for_status()
            rotated = response.headers.get("X-New-Token")
            if rotated and rotated.strip():
                token = self._token = rotated.strip()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
                                  error=f"AniRena HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError):
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
                                  error="AniRena search request failed")

        rows = payload.get("torrents") if isinstance(payload, dict) else None
        if rows is None and isinstance(payload, dict):
            data = payload.get("data")
            rows = data.get("torrents") if isinstance(data, dict) else None
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            return invalid_result(self.name, "Expected AniRena torrents array")
        releases = []
        warnings = ["AniRena search is title-based; returned titles are not identity proof."]
        detail_failures = 0
        # Search results omit file manifests and expose human-readable size_fmt.
        # Hydrate through the documented GET /torrent/{id} endpoint.
        for row in rows:
            detail = None
            torrent_id = row.get("id")
            if isinstance(torrent_id, str) and torrent_id.strip():
                try:
                    detail_response = await self.client.get(
                        self.BASE + "/torrent/" + torrent_id.strip(),
                        headers={"Authorization": "Bearer " + token},
                    )
                    if detail_response.status_code == 401:
                        token = await self._authenticate()
                        if token:
                            detail_response = await self.client.get(
                                self.BASE + "/torrent/" + torrent_id.strip(),
                                headers={"Authorization": "Bearer " + token},
                            )
                    if detail_response.status_code == 429:
                        detail_failures += 1
                    elif detail_response.status_code == 200:
                        rotated = detail_response.headers.get("X-New-Token")
                        if rotated and rotated.strip():
                            token = self._token = rotated.strip()
                        detail_payload = detail_response.json()
                        if isinstance(detail_payload, dict):
                            detail = detail_payload
                    else:
                        detail_failures += 1
                except (httpx.HTTPError, ValueError):
                    detail_failures += 1
            normalized = dict(row)
            if detail:
                normalized.update(detail)
            normalized.setdefault("infohash", row.get("info_hash_v1") or row.get("info_hash"))
            normalized.setdefault("filesize", row.get("size_bytes") or row.get("total_size"))
            if not normalized.get("filesize"):
                normalized["filesize"] = _size_fmt_bytes(row.get("size_fmt"))
            normalized.setdefault("magnet", row.get("magnet_uri") or row.get("magnet_link"))
            # AniRena documents distinct browser, torrent-file and magnet routes.
            # The old code copied torrent_url into the generic "url" field,
            # causing a download endpoint to be rendered as the release page.
            if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", str(torrent_id or "")):
                normalized["page_url"] = f"https://www.anirena.com/torrent/{torrent_id}"
                normalized.setdefault(
                    "torrent_file_url",
                    row.get("torrent_url") or f"https://www.anirena.com/torrents/{torrent_id}.torrent",
                )
                normalized.pop("url", None)
                normalized.pop("torrent_url", None)
            if not normalized.get("files") and detail:
                normalized["files"] = detail.get("files")
            detail_files = normalized.get("files")
            if isinstance(detail_files, list):
                exact_total = 0
                has_file_sizes = False
                for entry in detail_files:
                    if isinstance(entry, dict):
                        raw_size = entry.get("size", entry.get("size_bytes", entry.get("length")))
                        if isinstance(raw_size, int) and not isinstance(raw_size, bool) and raw_size >= 0:
                            exact_total += raw_size
                            has_file_sizes = True
                if has_file_sizes:
                    normalized["filesize"] = exact_total
            release = normalize_release(self.name, normalized)
            if release is not None:
                releases.append(release)
        if detail_failures:
            warnings.append(f"Torrent detail unavailable for {detail_failures} of {len(rows)} results; manifests may be incomplete.")
        status = ProviderStatus.PARTIAL if detail_failures and releases else (ProviderStatus.OK if releases else ProviderStatus.EMPTY)
        return ProviderResult(self.name, status, items=releases, warnings=warnings)
