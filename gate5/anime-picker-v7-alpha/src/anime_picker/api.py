from __future__ import annotations
import asyncio
import os
import re
import time
from collections import deque
from pathlib import Path
import json
import tempfile
from urllib.parse import urlsplit
from dotenv import load_dotenv
from threading import BoundedSemaphore, Lock
from typing import Any
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_ENV = {
    "ANIDB_CLIENT_NAME": "animepickerhttp", "ANIDB_CLIENT_VERSION": "1",
    "ANIME_PICKER_ALLOWED_HOSTS": "localhost,127.0.0.1,testserver",
    "ANIME_PICKER_RATE_LIMIT": "60", "ANIME_PICKER_RATE_WINDOW_SECONDS": "60",
    "ANIME_PICKER_RATE_LIMIT_MAX_CLIENTS": "4096",
    "ANIME_PICKER_SEARCH_MAX_CONCURRENCY": "4",
}
def _ensure_local_env() -> None:
    if ENV_PATH.exists():
        return
    content = "# Anime Picker local configuration; managed by /settings.\n"
    content += "".join(f"{key}={json.dumps(value)}\n" for key, value in DEFAULT_ENV.items())
    fd, temporary = tempfile.mkstemp(prefix=".env.", dir=PROJECT_ROOT, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.chmod(temporary, 0o600)
        os.replace(temporary, ENV_PATH)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
_ensure_local_env()
load_dotenv(ENV_PATH, override=False)

SETTINGS_KEYS = set(DEFAULT_ENV) | {"NEKOBT_API_KEY", "MAL_CLIENT_ID", "ANIRENA_API_KEY",
    "JIKAN_EPISODE_METADATA", "TENRAI_EPISODE_METADATA", "ANIME_METADATA_CROSSWALKS"}
class SettingsSaveRequest(BaseModel):
    values: dict[str, str]


from .domain import EpisodeType, ExternalId, ProviderResult, ProviderStatus
from .episode_resolver import EpisodeBinding, EpisodeQuery, EpisodeResolver
from .identity import IdentityQuery, IdentityResolver
from .orchestrator import SearchOrchestrator
from .providers import AniDBProvider, AniListProvider, NekoBTProvider, SeaDexProvider, TsukiHimeProvider
from .providers.jikan import JikanProvider
from .providers.tenrai import TenraiProvider
from .providers.mal import MalProvider
from .providers.anirena import AniRenaProvider
from .providers.animetosho import AnimeToshoProvider, AnimeToshoLegacyProvider
from .providers.kitsu import KitsuProvider
from .providers.aniworks import AniworksProvider
from .providers.animap import AniMapProvider
from .providers.tokyotosho import TokyoToshoProvider
from .providers.tokyoinsider import TokyoInsiderProvider
from .release_discovery import apply_seadex_lookup, bind_episode_key, build_discovery_report, resolve_batch_manifest

class CandidateRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)
    year: int | None = Field(default=None, ge=1900, le=2200)
    format: str = Field(default="", max_length=32)

class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)
    selected_anilist_id: int = Field(gt=0)
    season_number: int | None = Field(default=None, ge=1, le=99)
    limit: int = Field(default=30, ge=1, le=100)

class ProviderTestRequest(BaseModel):
    query: str = Field(default="Frieren", min_length=2, max_length=80)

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

def _mal_ids(value: Any) -> set[int]:
    """Collect explicit MyAnimeList IDs from provider metadata; never infer from titles."""
    found: set[int] = set()
    if isinstance(value, dict):
        for key in ("mal_id", "malId", "myanimelist_id", "myanimelistId"):
            raw = value.get(key)
            values = raw if isinstance(raw, list) else [raw]
            for item in values:
                if isinstance(item, int) and not isinstance(item, bool) and item > 0:
                    found.add(item)
                elif isinstance(item, str) and item.strip().isdigit() and int(item.strip()) > 0:
                    found.add(int(item.strip()))
        for child in value.values():
            found.update(_mal_ids(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_mal_ids(child))
    return found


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
    # Search using the user's original query, not the longest token found
    # across every AniList synonym. Synonym tokens can be shared by unrelated
    # works (e.g. "Marumaru" also matches Hitoribocchi), contaminating every
    # title-only provider. Exact provider IDs/metadata remain the verification
    # boundary; this query is only a recall hint.
    titles = [query]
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


def _public_release(r: Any, *, identity_verified: bool = False,
                    identity_reason: str = "", episode_reason: str = "") -> dict:
    return {"provider": r.provider, "title": r.title, "release_kind": r.release_kind.value,
        "season": r.season_number,
        "season_context": r.effective_season_number,
        "episode_type": r.episode_type.value, "episodes": list(r.episodes),
        "size_bytes": r.size_bytes, "seeders": r.seeders, "is_batch": r.is_batch,
        "page_url": r.page_url if r.page_url.startswith("https://") else "",
        "identity_verified": identity_verified,
        "identity_verification_reason": identity_reason,
        "episode_verification_reason": episode_reason}

def _episode_verification(release: Any) -> tuple[bool, bool, str]:
    """Return (fully_verified, batch_partial, reason) from authoritative file outcomes.

    NON_EPISODE_EXTRA assets such as OP/ED files do not count as episodes.
    Unknown or malformed outcomes remain unresolved; they are never promoted.
    """
    if getattr(release, "resolved_episode_keys", ()):
        return True, False, ""

    outcomes = (getattr(release, "external_ids", {}) or {}).get(
        "episode_resolution_outcomes"
    )
    if isinstance(outcomes, (list, tuple)) and outcomes:
        extras = sum(
            isinstance(item, dict) and item.get("status") == "NON_EPISODE_EXTRA"
            for item in outcomes
        )
        episode_outcomes = [
            item for item in outcomes
            if not (isinstance(item, dict) and item.get("status") == "NON_EPISODE_EXTRA")
        ]
        if not episode_outcomes:
            return False, False, (
                "Batch contains no episode-bearing files; non-episode extras were ignored."
            )
        resolved = sum(
            isinstance(item, dict) and item.get("status") == "RESOLVED"
            for item in episode_outcomes
        )
        total = len(episode_outcomes)
        extra_note = (
            f" ({extras} non-episode extra{'s' if extras != 1 else ''} ignored)"
            if extras else ""
        )
        if resolved == total:
            return True, False, f"All {total} batch episodes resolved{extra_note}."
        if resolved:
            return False, True, f"Resolved {resolved} of {total} batch episodes{extra_note}."
        return False, False, "No confirmed episode mapping is available for this release."

    files = getattr(release, "files", ()) or ()
    if getattr(release, "is_batch", False) and files:
        # Without resolver outcomes, every manifest entry must be resolved.
        # This is deliberately conservative: extras cannot be guessed from filenames.
        resolved = sum(
            getattr(item, "episode_number", None) is not None
            and getattr(item, "confidence", 0) >= 1.0
            for item in files
        )
        total = len(files)
        if resolved == total:
            return True, False, ""
        if resolved:
            return False, True, f"Resolved {resolved} of {total} batch files."
    return False, False, "No confirmed episode mapping is available for this release."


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
        if os.getenv("JIKAN_EPISODE_METADATA", "").strip() == "1":
            bundle["jikan"] = JikanProvider(client=client)
        if os.getenv("TENRAI_EPISODE_METADATA", "").strip() == "1":
            bundle["tenrai"] = TenraiProvider(client=client)
        if os.getenv("MAL_CLIENT_ID", "").strip():
            bundle["mal"] = MalProvider(client=client)
        if os.getenv("ANIME_METADATA_CROSSWALKS", "").strip() == "1":
            bundle["kitsu"] = KitsuProvider(client=client)
            bundle["aniworks"] = AniworksProvider(client=client)
        if os.getenv("ANIRENA_API_KEY", "").strip():
            bundle["anirena"] = AniRenaProvider(
                client=client, api_key=os.getenv("ANIRENA_API_KEY", "").strip()
            )
        bundle["animetosho"] = AnimeToshoLegacyProvider(client=client)
        bundle["animetosho_new"] = AnimeToshoProvider(client=client)
        bundle["tokyotosho"] = TokyoToshoProvider(client=client)
        bundle["tokyoinsider"] = TokyoInsiderProvider(client=client)
        bundle["animap"] = AniMapProvider(client=client)
        # AniDB HTTP API access requires a registered client name. Keep the
        # provider disabled, rather than inventing credentials, when absent.
        anidb_client_name = os.getenv("ANIDB_CLIENT_NAME", "").strip()
        if anidb_client_name:
            try:
                anidb_client_version = int(os.getenv("ANIDB_CLIENT_VERSION", "1"))
            except ValueError as exc:
                raise RuntimeError("ANIDB_CLIENT_VERSION must be a positive integer") from exc
            bundle["anidb"] = AniDBProvider(
                client=client, client_name=anidb_client_name,
                client_version=anidb_client_version,
            )
        else:
            bundle["anidb"] = None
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

    @app.post("/api/providers/test")
    async def test_providers(request: ProviderTestRequest):
        """Run small read-only live searches against configured provider adapters."""
        query = request.query.strip()
        # Include ID-scoped sources such as AniDB: without an anime ID they
        # report SKIPPED rather than disappearing from the diagnostics.
        excluded = {"client"}
        providers = [(name, provider) for name, provider in bundle.items()
                     if name not in excluded and provider is not None]
        async def probe(name: str, provider: Any) -> dict:
            search_method = getattr(provider, "search", None)
            # These adapters deliberately require a resolved identity, not a title.
            if name == "seadex":
                return {"provider": name, "status": "SKIPPED", "received": 0,
                        "message": "Requires a verified AniList ID; it is tested during an anime search."}
            if not callable(search_method):
                return {"provider": name, "status": "SKIPPED",
                        "message": "This source requires an anime ID; test it from an anime search."}
            try:
                import inspect
                parameters = inspect.signature(search_method).parameters
                if "per_page" in parameters:
                    # AniListProvider exposes per_page, not the torrent-provider limit argument.
                    call = search_method(query, per_page=1)
                elif "max_pages" in parameters and "enrich_batches" in parameters:
                    # Keep diagnostics cheap: one page only, no batch-manifest fan-out.
                    call = search_method(query, limit=1, max_pages=1, enrich_batches=False)
                else:
                    call = search_method(query, limit=1)
                result = await asyncio.wait_for(call, timeout=20.0)
                status = getattr(getattr(result, "status", None), "value",
                                 str(getattr(result, "status", "UNKNOWN")))
                received = len(getattr(result, "items", None)
                               or getattr(result, "candidates", None)
                               or getattr(result, "entries", None) or [])
                error = getattr(result, "error", None)
                ok = status in {"OK", "PARTIAL", "EMPTY"}
                return {"provider": name, "status": "CONNECTED" if ok else status.upper(),
                        "received": received,
                        "message": ("Connection successful" if ok else
                                    str(error or "Provider did not return a successful response"))[:240]}
            except asyncio.TimeoutError:
                return {"provider": name, "status": "TIMEOUT",
                        "received": 0, "message": "No response within 20 seconds"}
            except Exception as exc:
                return {"provider": name, "status": "ERROR", "received": 0,
                        "message": f"{type(exc).__name__}: {str(exc)[:160]}"}
        results = await asyncio.gather(*(probe(name, provider) for name, provider in providers))
        return {"query": query, "results": results,
                "connected": sum(item["status"] == "CONNECTED" for item in results),
                "tested": sum(item["status"] != "SKIPPED" for item in results)}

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

        mal_ids = [item.value for item in selected.external_ids if item.namespace.casefold() == "mal"]

        async def resolve_tsukihime_identity():
            provider = bundle.get("tsukihime")
            method = getattr(provider, "resolve_anime_identity", None)
            if callable(method) and len(mal_ids) == 1 and mal_ids[0].isdigit():
                try:
                    resolved = await asyncio.wait_for(
                        method(request.selected_anilist_id, int(mal_ids[0])), timeout=5.0
                    )
                    if resolved is not None:
                        return resolved
                except Exception:
                    pass
            # The AniList endpoint also exposes the MAL/AniDB crosswalk. Use
            # it when the selected AniList record has no MAL ID or the MAL
            # endpoint is temporarily unavailable.
            direct = getattr(provider, "resolve_anime_crosswalk", None)
            if callable(direct):
                expected_mal = int(mal_ids[0]) if len(mal_ids) == 1 and mal_ids[0].isdigit() else None
                try:
                    return await asyncio.wait_for(
                        direct(request.selected_anilist_id, expected_mal_id=expected_mal),
                        timeout=5.0,
                    )
                except Exception:
                    return None
            return None

        nekobt_media_id, tsukihime_identity = await asyncio.gather(
            resolve_provider("nekobt", "resolve_media_id"),
            resolve_tsukihime_identity(),
        )
        if tsukihime_identity is not None and all(
            isinstance(value, int) and not isinstance(value, bool) and value > 0
            for value in (
                getattr(tsukihime_identity, "tsukihime_id", None),
                getattr(tsukihime_identity, "anilist_id", None),
                getattr(tsukihime_identity, "mal_id", None),
                getattr(tsukihime_identity, "anidb_id", None),
            )
        ) and tsukihime_identity.anilist_id == request.selected_anilist_id \
                and len(mal_ids) == 1 and tsukihime_identity.mal_id == int(mal_ids[0]):
            tsukihime_anime_id = str(tsukihime_identity.tsukihime_id)
        else:
            tsukihime_identity = None
            tsukihime_anime_id = await resolve_provider("tsukihime", "resolve_anime_id")

        # AniMap is a second exact-ID crosswalk path if TsukiHime's resolver is unavailable.
        anime_tosho_anidb_id = tsukihime_identity.anidb_id if tsukihime_identity is not None else None
        animap = bundle.get("animap")
        animap_result = None
        animap_attempted = False
        if animap is not None and anime_tosho_anidb_id is None:
            animap_attempted = True
            try:
                expected_mal = int(mal_ids[0]) if len(mal_ids) == 1 and mal_ids[0].isdigit() else None
                animap_result = await asyncio.wait_for(animap.anisearch(
                    request.selected_anilist_id, expected_mal_id=expected_mal), timeout=6)
                safe_crosswalk_only = (
                    animap_result.status == ProviderStatus.PARTIAL
                    and bool(animap_result.warnings)
                    and all(w.startswith("aniSearch record not present") or
                            w.startswith("aniSearch metadata endpoint unavailable")
                            for w in animap_result.warnings)
                )
                if (animap_result.status == ProviderStatus.OK or safe_crosswalk_only):
                    if (type(animap_result.anidb_id) is int and animap_result.anidb_id > 0
                            and expected_mal is not None and animap_result.mal_id == expected_mal):
                        anime_tosho_anidb_id = animap_result.anidb_id
            except (asyncio.TimeoutError, ValueError, TypeError):
                animap_result = None

        searchable_providers = []
        opts = {}
        provider_resolution_failures = {}
        # Both adapters document title search. If an exact native crosswalk is
        # unavailable, still query with the user's title so releases carrying an
        # exact AniList ID in their own metadata can be verified. Title-only hits
        # remain unverified; this is not an identity fallback.
        if bundle.get("nekobt") is not None:
            searchable_providers.append(bundle["nekobt"])
            nekobt_options = {}
            if nekobt_media_id:
                nekobt_options["media_id"] = nekobt_media_id
            ssid = (os.getenv("NEKOBT_API_KEY", "").strip()
                    or os.getenv("NEKOBT_SSID", "").strip())
            if ssid:
                nekobt_options["ssid"] = ssid
            opts["nekobt"] = nekobt_options
            if not nekobt_media_id:
                provider_resolution_failures["nekobt"] = ProviderResult(
                    "nekobt", ProviderStatus.PARTIAL,
                    error="Exact NekoBT media mapping unavailable; title search used for candidate discovery only",
                    warnings=["Only exact AniList metadata can verify a returned release."],
                )

        if bundle.get("tsukihime") is not None:
            searchable_providers.append(bundle["tsukihime"])
            opts["tsukihime"] = ({"anime_id": tsukihime_anime_id}
                                 if tsukihime_anime_id else {})
            if not tsukihime_anime_id:
                provider_resolution_failures["tsukihime"] = ProviderResult(
                    "tsukihime", ProviderStatus.PARTIAL,
                    error="Exact TsukiHime anime mapping unavailable; title search used for candidate discovery only",
                    warnings=["Only exact AniList metadata can verify a returned release."],
                )

        # These title-search-only sources cannot establish an identity join.
        # Keep their results in the unverified section until a native crosswalk exists.
        if bundle.get("anirena") is not None:
            searchable_providers.append(bundle["anirena"])
            opts["anirena"] = {}
        if bundle.get("animetosho") is not None:
            searchable_providers.append(bundle["animetosho"])
        if bundle.get("animetosho_new") is not None:
            searchable_providers.append(bundle["animetosho_new"])
            if anime_tosho_anidb_id is not None:
                opts["animetosho_new"] = {"anidb_aid": anime_tosho_anidb_id}
        if bundle.get("tokyotosho") is not None:
            searchable_providers.append(bundle["tokyotosho"])
        if bundle.get("tokyoinsider") is not None:
            searchable_providers.append(bundle["tokyoinsider"])
        orchestrator = SearchOrchestrator(
            searchable_providers, timeout_seconds=90.0, max_concurrency=4
        )
        provider_query = _provider_search_query(request.query.strip(), selected)
        report = await orchestrator.search(
            provider_query, provider_options=opts, limit=request.limit
        )
        for provider_name, resolution_note in provider_resolution_failures.items():
            current = report.providers.get(provider_name)
            if current is not None:
                current.warnings.extend(resolution_note.warnings)
                if current.status == ProviderStatus.OK:
                    current.status = ProviderStatus.PARTIAL
            else:
                report.providers[provider_name] = resolution_note
        verified, unverified = [], []
        identity_states: dict[int, dict[str, str | bool]] = {}
        for release in report.releases:
            raw = release.external_ids.get("raw", {})
            # NekoBT search rows expose media_id, not an AniList ID. The
            # independently resolved native ID is the authoritative join.
            # Require an exact match, never a title match or mere query scope.
            native_match = (
                release.provider == "nekobt" and nekobt_media_id is not None
                and isinstance(raw, dict)
                and raw.get("media_id") == nekobt_media_id
            ) or (
                release.provider == "animetosho_new" and anime_tosho_anidb_id is not None
                and release.external_ids.get("raw_anidb_aid") == anime_tosho_anidb_id
            ) or (
                release.provider == "tsukihime" and tsukihime_anime_id is not None
                and isinstance(raw, dict)
                and (
                    str(raw.get("anime_id", "")) == tsukihime_anime_id
                    or (isinstance(raw.get("anime"), dict)
                        and str(raw["anime"].get("id", "")) == tsukihime_anime_id)
                )
            )
            # An explicit AniList ID returned in AniRena's raw torrent record is
            # authoritative only when it exactly matches the user-selected ID.
            # Title similarity, season text, and query scope are never identity proof.
            reported_ids = _anilist_ids(raw) if release.provider in {"nekobt", "tsukihime", "anirena"} else set()
            selected_mal_ids = {
                int(item.value) for item in selected.external_ids
                if item.namespace.casefold() in {"mal", "myanimelist"} and item.value.isdigit()
            }
            reported_mal_ids = _mal_ids(raw) if release.provider == "anirena" else set()
            anirena_mal_match = bool(
                selected_mal_ids and reported_mal_ids
                and selected_mal_ids == reported_mal_ids
                and (not reported_ids or reported_ids == {request.selected_anilist_id})
            )
            identity_match = (
                request.selected_anilist_id in reported_ids
                and reported_ids == {request.selected_anilist_id}
            ) or native_match or anirena_mal_match
            if identity_match:
                if reported_ids == {request.selected_anilist_id}:
                    identity_reason = "Exact AniList ID matches the selected anime."
                elif anirena_mal_match:
                    identity_reason = (
                        "Exact AniRena MAL ID matches the selected anime's MAL crosswalk."
                    )
                else:
                    identity_reason = "Exact provider-native crosswalk matches the selected anime."
                identity_states[id(release)] = {
                    "identity_verified": True,
                    "identity_reason": identity_reason,
                }
                release.anime_identity = identity.identity_key
                if release.is_batch and release.season_number is None:
                    release.effective_season_number = request.season_number
                # An AniRena record can prove anime identity without proving an
                # episode. Keep title-only batches out of episode ranking until
                # a real file manifest or explicit episode number is available.
                if release.provider == "anirena" and not release.episodes and not (
                    release.is_batch and release.files
                ):
                    unverified.append(_public_release(
                        release, identity_verified=True,
                        identity_reason=identity_reason,
                        episode_reason="No episode number or file manifest was supplied by AniRena.",
                    ))
                    # Do not let identity-only AniRena records enter ranking.
                    # The public diagnostic retains the proven identity state.
                    release.anime_identity = None
                else:
                    verified.append(release)
            else:
                if reported_ids and request.selected_anilist_id not in reported_ids:
                    reason = "AniList ID in provider metadata does not match the selected anime."
                elif len(reported_ids) > 1:
                    reason = "Provider metadata contains conflicting AniList IDs."
                else:
                    reason = "No exact AniList ID or trusted provider-native crosswalk was supplied."
                identity_states[id(release)] = {
                    "identity_verified": False,
                    "identity_reason": reason,
                }
                unverified.append(_public_release(release, identity_reason=reason))
        sea = await bundle["seadex"].lookup(request.selected_anilist_id)
        warnings = apply_seadex_lookup(verified, sea, anime_identity=identity.identity_key) if verified else []
        report.providers["seadex"] = ProviderResult("seadex", sea.status, error=sea.error,
            retry_after_seconds=sea.retry_after_seconds, warnings=list(sea.warnings) + warnings)

        anidb_warnings: list[str] = []
        anidb_lookup = None
        if "anidb" in bundle:
            anidb_provider = bundle.get("anidb")
            batch_releases = [release for release in verified if release.is_batch and release.files]
            # Resolve episode metadata for every identity-verified single release,
            # not only AnimeTosho rows. AnimeTosho's exact AniDB EID is preferred;
            # other sources are matched by the parsed episode number + type inside
            # the exact AniDB/MAL/AniList crosswalk and explicitly selected season.
            single_episode_releases = [release for release in verified
                if not release.is_batch and len(release.episodes) == 1
                and release.episode_type != EpisodeType.UNKNOWN]
            if not batch_releases and not single_episode_releases:
                anidb_result = ProviderResult(
                    "anidb", ProviderStatus.EMPTY,
                    warnings=["Episode resolution skipped: no verified AniDB episode IDs or batch manifests are available."],
                )
            elif request.season_number is None:
                anidb_result = ProviderResult(
                    "anidb", ProviderStatus.EMPTY,
                    warnings=["Episode resolution skipped: the request did not specify a season number."],
                )
            elif anime_tosho_anidb_id is None:
                anidb_result = ProviderResult(
                    "anidb", ProviderStatus.UNAVAILABLE,
                    error="Exact AniList/MAL/AniDB crosswalk unavailable; episode resolution suppressed.",
                )
            elif anidb_provider is None:
                anidb_result = ProviderResult(
                    "anidb", ProviderStatus.UNAVAILABLE,
                    error="ANIDB_CLIENT_NAME is not configured with a registered AniDB HTTP API client.",
                )
            else:
                try:
                    anidb_lookup = await asyncio.wait_for(
                        anidb_provider.get_anime_for_candidate(selected, anime_tosho_anidb_id),
                        timeout=20.0,
                    )
                except Exception:
                    anidb_lookup = None
                if (anidb_lookup is None or anidb_lookup.status != ProviderStatus.OK
                        or anidb_lookup.anime is None or anidb_lookup.mapping is None
                        or anidb_lookup.mapping.anilist_id != request.selected_anilist_id
                        or anidb_lookup.mapping.anidb_id != anime_tosho_anidb_id
                        or anidb_lookup.mapping.matched_namespace.casefold() != "mal"
                        or len(mal_ids) != 1 or anidb_lookup.mapping.matched_value != mal_ids[0]):
                    status = anidb_lookup.status if anidb_lookup is not None else ProviderStatus.UNAVAILABLE
                    error = anidb_lookup.error if anidb_lookup is not None else "AniDB lookup failed or timed out."
                    anidb_result = ProviderResult(
                        "anidb", status, error=error,
                        retry_after_seconds=getattr(anidb_lookup, "retry_after_seconds", None),
                        warnings=list(getattr(anidb_lookup, "warnings", ()) or ()) + [
                            "No batch file was episode-bound because the exact AniDB/MAL mapping was not confirmed."
                        ],
                    )
                else:
                    binding_evidence = (
                        f"AniDB anime {anime_tosho_anidb_id} exact MAL {mal_ids[0]} / "
                        f"AniList {request.selected_anilist_id} crosswalk; season {request.season_number} "
                        "is the explicitly selected search season."
                    )
                    bindings = tuple(
                        EpisodeBinding(
                            anidb_episode_id=episode.anidb_episode_id,
                            season_number=request.season_number,
                            evidence=binding_evidence,
                        )
                        for episode in anidb_lookup.anime.episodes
                        if episode.episode_type in {EpisodeType.TV, EpisodeType.SPECIAL}
                        and episode.episode_number is not None
                    )
                    resolver = EpisodeResolver()
                    resolved_files = 0
                    resolved_single_releases = 0
                    episodes_by_id = {episode.anidb_episode_id: episode for episode in anidb_lookup.anime.episodes}
                    # Prefer an exact AniDB EID when a source supplies one. Otherwise
                    # resolve only a single parsed episode number of the same episode
                    # type, scoped to the confirmed AniDB/MAL/AniList identity and
                    # the explicitly selected season. Specials remain a separate type.
                    for release in single_episode_releases:
                        if release.season_number not in (None, request.season_number):
                            anidb_warnings.append(
                                f"Skipped single '{release.title}': parsed season conflicts with selected season."
                            )
                            continue
                        if release.season_number is None:
                            release.season_number = request.season_number
                        raw = release.external_ids.get("raw") or {}
                        episode_id = release.external_ids.get("raw_anidb_eid")
                        exact_episode_id = episode_id if type(episode_id) is int and episode_id > 0 else None
                        query = EpisodeQuery(
                            anime_identity=identity.identity_key,
                            episode_type=release.episode_type,
                            season_number=request.season_number,
                            episode_number=None if exact_episode_id else release.episodes[0],
                            anidb_episode_id=exact_episode_id,
                        )
                        result = resolver.resolve(
                            identity, anidb_lookup.mapping, anidb_lookup.anime,
                            query, bindings=bindings,
                        )
                        if result.status.value == "RESOLVED" and result.resolved is not None:
                            try:
                                evidence = (
                                    "Exact AnimeTosho AniDB episode ID + AniDB/MAL/AniList crosswalk"
                                    if exact_episode_id else
                                    "Exact parsed episode number/type + AniDB/MAL/AniList crosswalk and selected season"
                                )
                                bind_episode_key(release, result.resolved.key,
                                    confidence=1.0, evidence=evidence)
                                release.episodes = ([result.resolved.key.episode_number]
                                    if result.resolved.key.episode_number else [])
                                release.episode_type = result.resolved.key.episode_type
                                resolved_single_releases += 1
                            except ValueError:
                                anidb_warnings.append(
                                    f"Release '{release.title}' episode binding rejected."
                                )
                        elif result.status.value in {"AMBIGUOUS", "UNVERIFIED_IDENTITY"}:
                            anidb_warnings.append(
                                f"Release '{release.title}' episode mapping was not unique or verified ({result.status.value})."
                            )
                    for release in batch_releases:
                        effective_season = (
                            release.season_number
                            if release.season_number is not None
                            else release.effective_season_number
                        )
                        if effective_season != request.season_number:
                            anidb_warnings.append(
                                f"Skipped batch '{release.title}': release season conflicts with selected season."
                            )
                            continue
                        try:
                            outcomes = resolve_batch_manifest(
                                release, identity, anidb_lookup.mapping, anidb_lookup.anime,
                                resolver, bindings=bindings, season_number=effective_season,
                            )
                        except (TypeError, ValueError) as exc:
                            anidb_warnings.append(f"Batch '{release.title}' episode resolution rejected: {exc}")
                            continue
                        release.external_ids["episode_resolution_outcomes"] = outcomes
                        resolved_files += sum(item.get("status") == "RESOLVED" for item in outcomes)
                    anidb_warnings.extend(list(anidb_lookup.warnings))
                    anidb_warnings.append(
                        f"Episode resolver mapped {resolved_files} batch files across {len(batch_releases)} verified manifests "
                        f"and {resolved_single_releases} exact-ID single releases (including identity-scoped number/type matches)."
                    )
                    anidb_result = ProviderResult(
                        "anidb", ProviderStatus.OK, warnings=anidb_warnings,
                    )
            report.providers["anidb"] = anidb_result
        # Optional supplementary MAL episode metadata. This is not an independent
        # identity proof and is never used to bind files or override AniDB.
        jikan_metadata = None
        jikan = bundle.get("jikan")
        if jikan is not None and len(mal_ids) == 1 and mal_ids[0].isdigit():
            try:
                episodes = await asyncio.wait_for(jikan.episodes(int(mal_ids[0])), timeout=25.0)
                jikan_metadata = {"status": episodes.status.value, "mal_id": episodes.mal_id,
                    "episodes": episodes.episodes, "warnings": episodes.warnings,
                    "retry_after_seconds": episodes.retry_after_seconds}
            except (asyncio.TimeoutError, ValueError):
                jikan_metadata = {"status": "UNAVAILABLE", "warnings": ["Jikan metadata lookup failed"]}
        # Additional MAL-derived metadata is supplementary, never identity proof.
        extra_metadata = {}
        if len(mal_ids) == 1 and mal_ids[0].isdigit():
            from dataclasses import asdict
            async def collect_mal_metadata(name):
                provider = bundle.get(name)
                if provider is None:
                    return
                try:
                    if name == "mal":
                        result = await asyncio.wait_for(provider.anime(int(mal_ids[0]),
                            client_id=os.getenv("MAL_CLIENT_ID", "")), timeout=15)
                    else:
                        result = await asyncio.wait_for(provider.episodes(int(mal_ids[0])), timeout=25)
                    data = asdict(result)
                    data["status"] = result.status.value
                    extra_metadata[name] = data
                except (asyncio.TimeoutError, ValueError, TypeError):
                    extra_metadata[name] = {"status": "UNAVAILABLE"}
            await asyncio.gather(collect_mal_metadata("mal"), collect_mal_metadata("tenrai"))
        # Supplementary crosswalks never override the selected identity or bind files.
        crosswalks = {}
        async def collect_crosswalk(name):
            provider = bundle.get(name)
            if provider is None:
                return
            try:
                kwargs = {"expected_mal_id": int(mal_ids[0])} if name == "aniworks" and len(mal_ids) == 1 and mal_ids[0].isdigit() else {}
                result = await asyncio.wait_for(provider.resolve(request.selected_anilist_id, **kwargs), timeout=12)
                from dataclasses import asdict
                data = asdict(result)
                data["status"] = result.status.value
                if name == "kitsu" and result.mal_id and mal_ids and result.mal_id not in mal_ids:
                    data = {"status": "PARTIAL", "warnings": ["MAL crosswalk conflicts with selected identity"]}
                crosswalks[name] = data
            except (asyncio.TimeoutError, ValueError, TypeError):
                crosswalks[name] = {"status": "UNAVAILABLE"}
        await asyncio.gather(collect_crosswalk("kitsu"), collect_crosswalk("aniworks"))
        if animap_result is not None:
            from dataclasses import asdict
            data = asdict(animap_result)
            data["status"] = animap_result.status.value
            if isinstance(animap_result.record, dict):
                data["record"] = {key: animap_result.record.get(key) for key in
                    ("id", "url", "title", "title_native", "type", "episodes", "external_ids", "related")}
            crosswalks["anisearch"] = data
        elif animap is not None and animap_attempted:
            crosswalks["anisearch"] = {"status": "UNAVAILABLE", "warnings": ["AniMap/aniSearch lookup failed"]}
        elif animap is not None:
            crosswalks["anisearch"] = {"status": "SKIPPED", "warnings": ["TsukiHime already supplied the exact AniDB crosswalk"]}
        app.state.last_provider_status = {k: _status(v) for k, v in report.providers.items()}
        ranked = build_discovery_report(report, anime_identity=identity.identity_key,
            season_number=request.season_number)
        # Attach real episode titles only from the already identity-verified AniDB
        # response. Episode type (TV/SPECIAL) remains a separate classification.
        if (anidb_lookup is not None and anidb_lookup.anime is not None
                and anidb_lookup.mapping is not None
                and anidb_lookup.mapping.anilist_id == request.selected_anilist_id
                and anidb_lookup.mapping.anidb_id == anime_tosho_anidb_id):
            def episode_title(item):
                titles = list(item.titles or ())
                titles.sort(key=lambda title: (
                    0 if title.language.casefold() in {"en", "eng"} else
                    1 if title.language.casefold() in {"ja", "x-jat"} else 2,
                    0 if title.kind.casefold() in {"main", "official"} else 1,
                    title.text.casefold(),
                ))
                return next((title.text.strip() for title in titles if title.text.strip()), None)
            title_by_key = {
                (item.episode_type.value, item.episode_number): episode_title(item)
                for item in anidb_lookup.anime.episodes
                if item.episode_number is not None and episode_title(item)
            }
            for choice in ranked.get("episode_choices", []):
                choice["episode_title"] = title_by_key.get(
                    (choice["episode_type"], choice["episode"])
                )
        # Independent alphabetical browser data. This list contains every raw
        # provider candidate, including unverified and identity-only releases;
        # it never feeds or modifies the strict episode ranking above.
        name_sorted_releases = []
        for release in report.releases:
            state = identity_states.get(id(release), {})
            identity_verified = bool(state.get("identity_verified", False))
            episode_verified, batch_partial, episode_reason = _episode_verification(release)
            item = _public_release(
                release,
                identity_verified=identity_verified,
                identity_reason=str(state.get("identity_reason", "Identity was not verified.")),
                episode_reason=episode_reason,
            )
            item["episode_verified"] = episode_verified
            item["verification_status"] = (
                "IDENTITY_AND_EPISODE_VERIFIED" if identity_verified and episode_verified else
                "IDENTITY_VERIFIED_BATCH_PARTIAL" if identity_verified and batch_partial else
                "IDENTITY_VERIFIED_EPISODE_UNRESOLVED" if identity_verified else
                "IDENTITY_UNVERIFIED"
            )
            name_sorted_releases.append(item)
        name_sorted_releases.sort(key=lambda item: (item.get("title") or "").casefold())
        return {"identity": {"identity_key": identity.identity_key, "anilist_id": request.selected_anilist_id,
            "title": _candidate(selected)["title"], "format": identity.format, "season_year": identity.season_year,
            "episodes": identity.episodes, "confirmed_by": "user"},
            "metadata_crosswalks": crosswalks,
            "supplementary_metadata": extra_metadata,
            "jikan_episode_metadata": jikan_metadata,
            "report": ranked, "unverified_releases": unverified[:50], "unverified_count": len(unverified),
            "name_sorted_releases": name_sorted_releases,
            "name_sorted_count": len(name_sorted_releases),
            "provider_status": list(app.state.last_provider_status.values()),
            "warnings": list(lookup.warnings) + warnings + anidb_warnings}

    static_dir = Path(__file__).with_name("static")
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    @app.post("/api/settings")
    async def save_settings(request: Request, payload: SettingsSaveRequest):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            raise HTTPException(status_code=403, detail="Settings must be saved from this local page.")
        unknown = set(payload.values) - SETTINGS_KEYS
        if unknown:
            raise HTTPException(status_code=400, detail="Unknown configuration field.")
        updates = {}
        for key, raw in payload.values.items():
            if not isinstance(raw, str) or any(ch in raw for ch in "\r\n\0"):
                raise HTTPException(status_code=422, detail="Invalid configuration value.")
            value = raw.strip()
            if key in {"ANIDB_CLIENT_VERSION", "ANIME_PICKER_RATE_LIMIT",
                "ANIME_PICKER_RATE_WINDOW_SECONDS", "ANIME_PICKER_RATE_LIMIT_MAX_CLIENTS",
                "ANIME_PICKER_SEARCH_MAX_CONCURRENCY"} and (not value.isdigit() or int(value) < 1):
                raise HTTPException(status_code=422, detail=f"{key} must be a positive integer.")
            if key in {"JIKAN_EPISODE_METADATA", "TENRAI_EPISODE_METADATA",
                "ANIME_METADATA_CROSSWALKS"} and value not in {"0", "1"}:
                raise HTTPException(status_code=422, detail=f"{key} must be 0 or 1.")
            updates[key] = value
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
        output, written = [], set()
        for line in lines:
            match = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
            if match and match.group(1) in updates:
                key = match.group(1)
                if key not in written:
                    output.append(f"{key}={json.dumps(updates[key], ensure_ascii=False)}")
                    written.add(key)
            else:
                output.append(line)
        for key, value in updates.items():
            if key not in written:
                output.append(f"{key}={json.dumps(value, ensure_ascii=False)}")
        fd, temporary = tempfile.mkstemp(prefix=".env.", dir=PROJECT_ROOT, text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write("\n".join(output).rstrip() + "\n")
            os.chmod(temporary, 0o600)
            os.replace(temporary, ENV_PATH)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return {"saved": True, "restart_required": True,
            "message": "Saved to local .env. Restart Anime Picker to apply changes."}

    @app.get("/names", include_in_schema=False)
    async def names_browser():
        return FileResponse(static_dir / "names.html")

    @app.get("/settings", include_in_schema=False)
    async def settings():
        return FileResponse(static_dir / "settings.html")
    @app.get("/", include_in_schema=False)
    async def index():
        return FileResponse(static_dir / "index.html")
    return app

app = create_app()
