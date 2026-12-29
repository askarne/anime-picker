"""Conservative anime identity scoring and explicit candidate confirmation.

A search result is never an identity until the caller explicitly confirms it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata
from typing import Iterable

from .domain import ExternalId
from .providers.anilist import AniListCandidate, AniListRelation, AniListTitle


@dataclass(frozen=True, slots=True)
class IdentityQuery:
    title: str = ""
    external_ids: tuple[ExternalId, ...] = ()
    year: int | None = None
    format: str = ""
    country_of_origin: str = ""

    def __post_init__(self) -> None:
        if self.year is not None and (isinstance(self.year, bool) or not 1900 <= self.year <= 2200):
            raise ValueError("year must be between 1900 and 2200")
        namespaces = [item.namespace.casefold() for item in self.external_ids]
        if len(namespaces) != len(set(namespaces)):
            raise ValueError("only one explicit ID per namespace is allowed")


@dataclass(frozen=True, slots=True)
class AnimeIdentity:
    identity_key: str
    external_ids: tuple[ExternalId, ...]
    title: AniListTitle
    synonyms: tuple[str, ...]
    format: str
    season_year: int | None
    episodes: int | None
    country_of_origin: str
    relations: tuple[AniListRelation, ...]


@dataclass(frozen=True, slots=True)
class ScoredCandidate:
    candidate: AniListCandidate
    score: float
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IdentityResolution:
    status: str  # NEEDS_CONFIRMATION | AMBIGUOUS | NO_MATCH
    query: IdentityQuery
    ranked: tuple[ScoredCandidate, ...] = ()
    recommended_anilist_id: int | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class IdentityConfirmation:
    identity: AnimeIdentity
    confirmed_by: str = "user"


def normalize_title(value: str) -> str:
    """Normalize Unicode and punctuation without attempting lossy transliteration."""
    value = unicodedata.normalize("NFKC", value).casefold()
    value = "".join(ch if ch.isalnum() else " " for ch in value)
    return " ".join(value.split())


def _candidate_titles(candidate: AniListCandidate) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        value for value in (
            candidate.title.romaji,
            candidate.title.english,
            candidate.title.native,
            candidate.title.user_preferred,
            *candidate.synonyms,
        ) if normalize_title(value)
    ))


def _token_similarity(left: str, right: str) -> float:
    a, b = set(left.split()), set(right.split())
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _title_score(query_title: str, candidate: AniListCandidate) -> tuple[float, str | None]:
    query_norm = normalize_title(query_title)
    if not query_norm:
        return 0.0, None
    normalized = [(raw, normalize_title(raw)) for raw in _candidate_titles(candidate)]
    for raw, value in normalized:
        if query_norm == value:
            return 0.72, f"exact title match: {raw}"
    best = max(((_token_similarity(query_norm, value), raw, value)
                for raw, value in normalized), default=(0.0, "", ""))
    similarity, raw, value = best
    query_tokens = set(query_norm.split())
    value_tokens = set(value.split())
    # A one-word franchise query (e.g. "Frieren") is not an exact work match:
    # sequels, OVAs and spin-offs often repeat the franchise's English title.
    # Keep those candidates visible, but score them below a full title match.
    sequel_markers = re.compile(
        r"\\b(?:season\\s*\\d+|\\d+(?:st|nd|rd|th)\\s+season|"
        r"part\\s*\\d+|cour\\s*\\d+|second\\s+season|"
        r"third\\s+season|final\\s+season)\\b",
        re.IGNORECASE,
    )
    explicit_sequel_query = bool(sequel_markers.search(query_title))
    if len(query_tokens) == 1 and query_tokens <= value_tokens:
        score = 0.48
        if sequel_markers.search(raw) and not explicit_sequel_query:
            score -= 0.20
            return score, f"franchise-token match; sequel marker detected: {raw}"
        return score, f"single-token franchise match: {raw}"
    if query_tokens <= value_tokens:
        score = 0.56
        if sequel_markers.search(raw) and not explicit_sequel_query:
            score -= 0.20
            return score, f"partial franchise match; sequel marker detected: {raw}"
        return score, f"partial title match: {raw}"
    if similarity >= 0.5:
        return min(0.50, 0.30 + similarity * 0.20), f"title token similarity: {raw} ({similarity:.2f})"
    return 0.0, None


def _id_map(ids: Iterable[ExternalId]) -> dict[str, str]:
    return {item.namespace.casefold(): item.value.strip() for item in ids}


class IdentityResolver:
    """Scores AniList candidates; confirmation is a separate explicit operation."""

    def __init__(self, *, confirmation_threshold: float = 0.72, ambiguity_margin: float = 0.08):
        if not 0 <= confirmation_threshold <= 1:
            raise ValueError("confirmation_threshold must be between 0 and 1")
        if not 0 <= ambiguity_margin <= 1:
            raise ValueError("ambiguity_margin must be between 0 and 1")
        self.confirmation_threshold = confirmation_threshold
        self.ambiguity_margin = ambiguity_margin

    def resolve(self, query: IdentityQuery, candidates: Iterable[AniListCandidate]) -> IdentityResolution:
        candidate_list = list(candidates)
        if not candidate_list:
            return IdentityResolution("NO_MATCH", query)

        requested_ids = _id_map(query.external_ids)
        scored: list[ScoredCandidate] = []
        for candidate in candidate_list:
            available_ids = _id_map(candidate.external_ids)
            reasons: list[str] = []
            score = 0.0

            if requested_ids:
                # Explicit IDs are authoritative: a partial namespace match is not enough.
                if not all(available_ids.get(namespace) == value for namespace, value in requested_ids.items()):
                    continue
                score = 1.0
                reasons.append("all supplied external IDs match exactly")
            else:
                title_points, title_reason = _title_score(query.title, candidate)
                score += title_points
                if title_reason:
                    reasons.append(title_reason)
                if query.year is not None and candidate.season_year is not None:
                    if query.year == candidate.season_year:
                        score += 0.12
                        reasons.append("season year matches")
                    else:
                        score -= 0.12
                        reasons.append("season year differs")
                if query.format and candidate.format:
                    if query.format.casefold() == candidate.format.casefold():
                        score += 0.10
                        reasons.append("format matches")
                    else:
                        score -= 0.08
                        reasons.append("format differs")
                if query.country_of_origin and candidate.country_of_origin:
                    if query.country_of_origin.casefold() == candidate.country_of_origin.casefold():
                        score += 0.03
                        reasons.append("country of origin matches")
                    else:
                        score -= 0.02
                        reasons.append("country of origin differs")
                score = max(0.0, min(0.99, score))

            scored.append(ScoredCandidate(candidate, round(score, 4), tuple(reasons)))

        scored.sort(key=lambda item: (-item.score, item.candidate.anilist_id))
        if not scored:
            return IdentityResolution(
                "NO_MATCH", query,
                warnings=("No candidate matched every supplied external ID.",),
            )

        top = scored[0]
        second_score = scored[1].score if len(scored) > 1 else 0.0
        if top.score < self.confirmation_threshold:
            status = "NO_MATCH"
            recommended = None
        elif len(scored) > 1 and top.score - second_score < self.ambiguity_margin:
            status = "AMBIGUOUS"
            recommended = None
        else:
            # This is a recommendation only. No AnimeIdentity is created here.
            status = "NEEDS_CONFIRMATION"
            recommended = top.candidate.anilist_id
        return IdentityResolution(status, query, tuple(scored), recommended)

    @staticmethod
    def confirm(resolution: IdentityResolution, anilist_id: int) -> IdentityConfirmation:
        if resolution.status == "NO_MATCH":
            raise ValueError("cannot confirm a NO_MATCH resolution")
        selected = next((item.candidate for item in resolution.ranked
                         if item.candidate.anilist_id == anilist_id), None)
        if selected is None:
            raise ValueError("selected candidate is not part of this resolution")
        ids = tuple(sorted(selected.external_ids, key=lambda item: item.namespace))
        identity = AnimeIdentity(
            identity_key=f"anilist:{selected.anilist_id}",
            external_ids=ids,
            title=selected.title,
            synonyms=selected.synonyms,
            format=selected.format,
            season_year=selected.season_year,
            episodes=selected.episodes,
            country_of_origin=selected.country_of_origin,
            relations=selected.relations,
        )
        return IdentityConfirmation(identity=identity)
