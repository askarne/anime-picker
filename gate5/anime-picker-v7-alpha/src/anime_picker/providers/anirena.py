"""AniRena API adapter.

The permanent API key is exchanged for a short-lived bearer token. Search is
read-only and uses the documented POST /api/v1/torrents/search contract.
"""
from __future__ import annotations

import httpx

from ..domain import ProviderResult, ProviderStatus
from .base import HttpProvider
from .normalization import normalize_release, invalid_result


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
                self._token = rotated.strip()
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
        for row in rows:
            normalized = dict(row)
            normalized.setdefault("infohash", row.get("info_hash_v1") or row.get("info_hash"))
            normalized.setdefault("filesize", row.get("size_bytes") or row.get("total_size"))
            normalized.setdefault("magnet", row.get("magnet_uri") or row.get("magnet_link"))
            normalized.setdefault("url", row.get("url") or row.get("torrent_url"))
            release = normalize_release(self.name, normalized)
            if release is not None:
                releases.append(release)
        return ProviderResult(
            self.name, ProviderStatus.OK if releases else ProviderStatus.EMPTY,
            items=releases,
            warnings=["AniRena search is title-based; returned titles are not identity proof."],
        )
