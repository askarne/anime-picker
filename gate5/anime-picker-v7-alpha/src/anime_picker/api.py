from __future__ import annotations
import asyncio
import os
import re
import time
from collections import deque
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Any
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from .domain import ExternalId, ProviderResult, ProviderStatus
from .identity import IdentityQuery, IdentityResolver
from .orchestrator import SearchOrchestrator
from .providers import AniListProvider, NekoBTProvider, SeaDexProvider, TsukiHimeProvider
from .release_discovery import apply_seadex_lookup, build_discovery_report

class CandidateRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)
    year: int | None = Field(default=None, ge=1900, le=2200)
    format: str = Field(default="", max_length=32)

class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)
    selected_anilist_id: int = Field(gt=0)
    season_number: int | None = Field(default=None, ge=1, le=99)
    limit: int = Field(default=30, ge=1, le=100)

def _candidate(item: Any, score: float | None = None, reasons=()) -> dict:
    t = item.title
    result = {"anilist_id": item.anilist_id, "title": {"romaji": t.romaji, "english": t.english,
        "native": t.native, "user_preferred": t.user_preferred}, "synonyms": list(item.synonyms),
        "format": item.format, "status": item.status, "season_year": item.season_year,
        "episodes": item.episodes, "country_of_origin": item.country_of_origin,
        "external_ids": [{"namespace": x.namespace, "value": x.value} for x in item.external_ids],
        "relations": [{"relation_type": x.relation_type, "anilist_id": x.anilist_id,
            "media_type": x.media_type, "format": x.format,
            "title": {"romaji": x.title.romaji, "english": x.title.english,
                "native": x.title.native, "user_preferred": x.title.user_preferred}}
            for x in item.relations]}
    if score is not None:
        result["score"], result["reasons"] = score, list(reasons)
    return result

def _anilist_ids(value: Any) -> set[int]:
    found: set[int] = set()
    if isinstance(value, dict):
        for key in ("anilist_id", "anilistId", "anilist_ids", "anilist"):
            raw = value.get(key)
            if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0:
                found.add(raw)
            elif isinstance(raw, str) and raw.strip().isdigit() and int(raw.strip()) > 0:
                found.add(int(raw.strip()))
            elif isinstance(raw, list):
                for x in raw:
                    if isinstance(x, int) and not isinstance(x, bool) and x > 0: found.add(x)
                    elif isinstance(x, str) and x.strip().isdigit() and int(x.strip()) > 0: found.add(int(x.strip()))
            elif isinstance(raw, dict):
                for k in ("id", "value"):
                    x = raw.get(k)
                    if isinstance(x, int) and not isinstance(x, bool) and x > 0: found.add(x)
                    elif isinstance(x, str) and x.strip().isdigit() and int(x.strip()) > 0: found.add(int(x.strip()))
        for child in value.values():
            found.update(_anilist_ids(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_anilist_ids(child))
    return found

def _provider_search_query(query: str, candidate: Any) -> str:
    """Choose a compact title token for provider search, alongside exact ID filters.

    Provider search endpoints often use token/substring matching and can miss
    releases when the user's full title contains season suffixes. The provider
    native ID remains the actual scope; this term only broadens recall inside
    that already-resolved anime.
    """
    stopwords = {
        "a", "an", "and", "of", "the", "no", "to", "in", "on",
        "season", "series", "part", "cour", "second", "third",
        "first", "final", "movie", "special", "tv", "ova", "ona",
        "s", "2nd", "3rd", "1st",
    }
    titles = [
        query,
        getattr(getattr(candidate, "title", None), "romaji", ""),
        getattr(getattr(candidate, "title", None), "english", ""),
        getattr(getattr(candidate, "title", None), "native", ""),
        *getattr(candidate, "synonyms", ()),
    ]
    tokens: list[str] = []
    seen: set[str] = set()
    for title in titles:
        if not isinstance(title, str):
            continue
        # Provider search endpoints are Latin/romaji-oriented. Unicode word
        # matching also includes CJK scripts, whose long tokens can outrank
        # the useful Romaji title (for example, Frieren's Japanese native title).
        for token in re.findall(r"[A-Za-z0-9]+", title):
            normalized = token.casefold()
            if len(normalized) < 3 or normalized in stopwords or normalized.isdigit():
                continue
            if normalized not in seen:
                seen.add(normalized)
                tokens.append(token)
    if not tokens:
        return query.strip()[:200]
    # Stable tie-break: prefer the first longest informative token encountered.
    return max(tokens, key=len)[:200]


def _public_release(r: Any) -> dict:
    return {"provider": r.provider, "title": r.title, "release_kind": r.release_kind.value,
        "season": r.season_number, "episode_type": r.episode_type.value, "episodes": list(r.episodes),
        "size_bytes": r.size_bytes, "seeders": r.seeders, "is_batch": r.is_batch,
        "page_url": r.page_url if r.page_url.startswith("https://") else "", "identity_verified": False}

def _status(r: Any) -> dict:
    return {"provider": r.provider, "status": r.status.value, "received": len(getattr(r, "items", []) or []),
        "error": r.error, "retry_after_seconds": r.retry_after_seconds, "warnings": list(r.warnings)}

def create_app(*, provider_bundle: dict[str, Any] | None = None) -> FastAPI:
    app = FastAPI(title="Anime Picker API", version="7.0.0-alpha", docs_url=None, redoc_url=None)
    allowed_hosts = [host.strip() for host in os.getenv("ANIME_PICKER_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if host.strip()]
    if not allowed_hosts:
        raise RuntimeError("ANIME_PICKER_ALLOWED_HOSTS must contain at least one host")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    if provider_bundle is None:
        import httpx
        client = httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=4.0), follow_redirects=False,
            headers={"User-Agent": "AnimePicker/7.0 (+api)"})
        bundle = {"client": client, "anilist": AniListProvider(client=client),
            "nekobt": NekoBTProvider(client=client), "tsukihime": TsukiHimeProvider(client=client),
            "seadex": SeaDexProvider(client=client)}
    else:
        bundle = dict(provider_bundle)
    app.state.providers, app.state.last_provider_status = bundle, {}

    # Per-process, per-client-IP fixed-window limiter for API routes. Only the
    # socket peer is trusted; forwarded headers are deliberately ignored.
    limit = max(1, int(os.getenv("ANIME_PICKER_RATE_LIMIT", "60")))
    window = max(1, int(os.getenv("ANIME_PICKER_RATE_WINDOW_SECONDS", "60")))
    max_clients = max(1, int(os.getenv("ANIME_PICKER_RATE_LIMIT_MAX_CLIENTS", "4096")))
    max_search_concurrency = max(1, int(os.getenv("ANIME_PICKER_SEARCH_MAX_CONCURRENCY", "4")))
    search_slots = BoundedSemaphore(max_search_concurrency)
    buckets: dict[str, deque[float]] = {}
    bucket_lock = Lock()

    @app.middleware("http")
    async def search_concurrency_limit(request: Request, call_next):
        if request.url.path != "/api/search":
            return await call_next(request)
        if not search_slots.acquire(blocking=False):
            return JSONResponse(status_code=503,
                content={"detail": "Search capacity is busy; retry shortly."},
                headers={"Retry-After": "2"})
        try:
            return await call_next(request)
        finally:
            search_slots.release()

    @app.middleware("http")
    async def api_rate_limit(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        peer = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with bucket_lock:
            bucket = buckets.get(peer)
            if bucket is None:
                if len(buckets) >= max_clients:
                    stale = [key for key, entries in buckets.items()
                        if not entries or now - entries[-1] >= window]
                    for key in stale:
                        buckets.pop(key, None)
                if len(buckets) >= max_clients:
                    return JSONResponse(status_code=429,
                        content={"detail": "API rate limiter capacity reached."},
                        headers={"Retry-After": str(window), "X-RateLimit-Limit": str(limit),
                            "X-RateLimit-Remaining": "0"})
                bucket = buckets[peer] = deque()
            while bucket and now - bucket[0] >= window:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window - (now - bucket[0]) + 0.999))
                response = JSONResponse(status_code=429, content={"detail": "API request rate limit exceeded."},
                    headers={"Retry-After": str(retry_after), "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0"})
                return response
            bucket.append(now)
            remaining = max(0, limit - len(bucket))
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.on_event("shutdown")
    async def close_client():
        if bundle.get("client") is not None: await bundle["client"].aclose()

    @app.get("/healthz")
    async def health():
        return {"status": "ok", "service": "anime-picker-api", "version": "7.0.0-alpha"}

    @app.get("/api/providers/status")
    async def providers_status():
        return {"providers": list(app.state.last_provider_status.values())}

    @app.post("/api/meta/candidates")
    async def candidates(request: CandidateRequest):
        query = IdentityQuery(title=request.query.strip(), year=request.year, format=request.format.strip())
        lookup = await bundle["anilist"].search(query.title)
        app.state.last_provider_status["anilist"] = {"provider": "anilist", "status": lookup.status.value,
            "received": len(lookup.candidates), "error": lookup.error,
            "retry_after_seconds": lookup.retry_after_seconds, "warnings": list(lookup.warnings)}
        if not lookup.candidates and lookup.status not in {ProviderStatus.EMPTY}:
            raise HTTPException(status_code=503, detail={"provider": "anilist", "status": lookup.status.value,
                "error": lookup.error, "retry_after_seconds": lookup.retry_after_seconds})
        resolution = IdentityResolver().resolve(query, lookup.candidates)
        return {"status": resolution.status, "recommended_anilist_id": resolution.recommended_anilist_id,
            "candidates": [_candidate(x.candidate, x.score, x.reasons) for x in resolution.ranked[:15]],
            "warnings": list(resolution.warnings) + list(lookup.warnings)}

    @app.post("/api/search")
    async def search(request: SearchRequest):
        lookup = await bundle["anilist"].search(request.query.strip())
        app.state.last_provider_status["anilist"] = {"provider": "anilist", "status": lookup.status.value,
            "received": len(lookup.candidates), "error": lookup.error,
            "retry_after_seconds": lookup.retry_after_seconds, "warnings": list(lookup.warnings)}
        if not lookup.candidates and lookup.status != ProviderStatus.EMPTY:
            raise HTTPException(status_code=503, detail={"provider": "anilist", "status": lookup.status.value,
                "error": lookup.error, "retry_after_seconds": lookup.retry_after_seconds})
        selected = next((x for x in lookup.candidates if x.anilist_id == request.selected_anilist_id), None)
        if selected is None:
            raise HTTPException(status_code=409, detail="Selected AniList candidate is not present in current query results.")
        exact = IdentityQuery(external_ids=(ExternalId("anilist", str(request.selected_anilist_id)),))
        identity = IdentityResolver.confirm(IdentityResolver().resolve(exact, [selected]),
                                             request.selected_anilist_id).identity
        # Resolve provider-native IDs from the user's confirmed AniList ID
        # before searching. Never fall back to a title-only, unscoped search:
        # that could mix seasons or unrelated works with similar names.
        async def resolve_provider(provider_name: str, method_name: str):
            provider = bundle.get(provider_name)
            resolver = getattr(provider, method_name, None)
            if not callable(resolver):
                return None
            try:
                return await asyncio.wait_for(
                    resolver(request.selected_anilist_id), timeout=5.0
                )
            except Exception:
                # Provider-specific errors are represented as unavailable below;
                # exception text may contain request details and is not exposed.
                return None

        nekobt_media_id, tsukihime_anime_id = await asyncio.gather(
            resolve_provider("nekobt", "resolve_media_id"),
            resolve_provider("tsukihime", "resolve_anime_id"),
        )

        searchable_providers = []
        opts = {}
        provider_resolution_failures = {}
        if nekobt_media_id:
            searchable_providers.append(bundle["nekobt"])
            nekobt_options = {"media_id": nekobt_media_id}
            ssid = os.getenv("NEKOBT_SSID", "").strip()
            if ssid:
                nekobt_options["ssid"] = ssid
            opts["nekobt"] = nekobt_options
        else:
            provider_resolution_failures["nekobt"] = ProviderResult(
                "nekobt", ProviderStatus.UNAVAILABLE,
                error="AniList-to-provider media mapping unavailable; unscoped search suppressed",
                warnings=["No title-only fallback was attempted."],
            )

        if tsukihime_anime_id:
            searchable_providers.append(bundle["tsukihime"])
            opts["tsukihime"] = {"anime_id": tsukihime_anime_id}
        else:
            provider_resolution_failures["tsukihime"] = ProviderResult(
                "tsukihime", ProviderStatus.UNAVAILABLE,
                error="AniList-to-provider anime mapping unavailable; unscoped search suppressed",
                warnings=["No title-only fallback was attempted."],
            )

        orchestrator = SearchOrchestrator(
            searchable_providers, timeout_seconds=14.0, max_concurrency=2
        )
        provider_query = _provider_search_query(request.query.strip(), selected)
        report = await orchestrator.search(
            provider_query, provider_options=opts, limit=request.limit
        )
        report.providers.update(provider_resolution_failures)
        verified, unverified = [], []
        for release in report.releases:
            if request.selected_anilist_id in _anilist_ids(release.external_ids.get("raw", {})):
                release.anime_identity = identity.identity_key
                verified.append(release)
            else:
                unverified.append(_public_release(release))
        sea = await bundle["seadex"].lookup(request.selected_anilist_id)
        warnings = apply_seadex_lookup(verified, sea, anime_identity=identity.identity_key) if verified else []
        report.providers["seadex"] = ProviderResult("seadex", sea.status, error=sea.error,
            retry_after_seconds=sea.retry_after_seconds, warnings=list(sea.warnings) + warnings)
        app.state.last_provider_status = {k: _status(v) for k, v in report.providers.items()}
        ranked = build_discovery_report(report, anime_identity=identity.identity_key,
            season_number=request.season_number)
        return {"identity": {"identity_key": identity.identity_key, "anilist_id": request.selected_anilist_id,
            "title": _candidate(selected)["title"], "format": identity.format, "season_year": identity.season_year,
            "episodes": identity.episodes, "confirmed_by": "user"},
            "report": ranked, "unverified_releases": unverified[:50], "unverified_count": len(unverified),
            "provider_status": list(app.state.last_provider_status.values()),
            "warnings": list(lookup.warnings) + warnings}

    static_dir = Path(__file__).with_name("static")
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    @app.get("/", include_in_schema=False)
    async def index():
        return FileResponse(static_dir / "index.html")
    return app

app = create_app()
