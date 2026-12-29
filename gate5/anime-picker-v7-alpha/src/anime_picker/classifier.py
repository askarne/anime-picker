from __future__ import annotations
import re
from dataclasses import dataclass
from .domain import EpisodeType, ReleaseKind

BLURAY_RE = re.compile(r"\b(?:bd(?:rip|remux)?|blu[ .-]?ray|bdrip|b25|uhd|remux)\b", re.I)
WEB_RE = re.compile(r"\b(?:web[ .-]?(?:dl|rip)?|amzn|amazon|nf|netflix|cr|crunchyroll|dsnp|disney\+?|hidive|bilibili|adn)\b", re.I)
WEB_GROUP_RE = re.compile(r"^\s*\[(?:subsplease|erai[- ]?raws)\]", re.I)
SXXEYY_RE = re.compile(r"(?<![A-Za-z0-9])S(?P<season>\d{1,2})[ ._-]*E(?P<episode>\d{1,3})(?!\d)", re.I)
SEASON_EP_RE = re.compile(r"\bSeason\s*(?P<season>\d{1,2})\s*(?:[-,: ]*)Episode\s*(?P<episode>\d{1,3})\b", re.I)
EP_WORD_RE = re.compile(r"\b(?:episode|ep)\s*0*(?P<episode>\d{1,3})\b", re.I)
DASH_EP_RE = re.compile(r"\s-\s0*(?P<episode>\d{1,3})(?:v\d)?(?=\s*(?:[\[(]|\.(?:mkv|mp4)\b|$))", re.I)
PACK_RANGE_RE = re.compile(r"\s-\s0*(?P<start>\d{1,3})\s*[-~–]\s*0*(?P<end>\d{1,3})(?=\s*(?:[\[(]|$))", re.I)
RANGE_RE = re.compile(r"(?<!\d)0*(?P<start>\d{1,3})\s*[-~–]\s*0*(?P<end>\d{1,3})(?!\d)")
BATCH_RE = re.compile(r"\b(?:batch|complete|全集|boxset|box set)\b", re.I)

@dataclass(frozen=True, slots=True)
class ParsedTitle:
    season_number: int | None
    episodes: tuple[int, ...]
    is_batch: bool
    episode_type: EpisodeType
    release_kind: ReleaseKind
    confidence: float
    evidence: str

def classify_release(title: str) -> ReleaseKind:
    if BLURAY_RE.search(title):
        return ReleaseKind.BLURAY
    if WEB_RE.search(title) or WEB_GROUP_RE.search(title):
        return ReleaseKind.WEB
    return ReleaseKind.OTHER

def _valid_episode(value: int) -> bool:
    return 0 < value <= 500 and not 1900 <= value <= 2100

def parse_release_title(title: str, *, batch_hint: bool = False) -> ParsedTitle:
    text = title or ""
    low = text.lower()
    if re.search(r"\b(movie|film)\b", low):
        kind = EpisodeType.MOVIE
    elif re.search(r"\bova\b", low):
        kind = EpisodeType.OVA
    elif re.search(r"\bona\b", low):
        kind = EpisodeType.ONA
    elif re.search(r"\b(special|specials|sp\d*)\b", low):
        kind = EpisodeType.SPECIAL
    else:
        kind = EpisodeType.TV

    season: int | None = None
    episodes: tuple[int, ...] = ()
    confidence = 0.0
    evidence = "unresolved"
    match = SXXEYY_RE.search(text)
    if match:
        season, episode = int(match.group("season")), int(match.group("episode"))
        if _valid_episode(episode):
            episodes, confidence, evidence = (episode,), 0.99, "SxxEyy"
    else:
        match = SEASON_EP_RE.search(text)
        if match:
            season, episode = int(match.group("season")), int(match.group("episode"))
            if _valid_episode(episode):
                episodes, confidence, evidence = (episode,), 0.98, "Season/ Episode phrase"
        else:
            season_match = re.search(r"\bSeason\s*(\d{1,2})\b|\bS(\d{1,2})\b", text, re.I)
            if season_match:
                season = int(next(x for x in season_match.groups() if x is not None))
            episode_match = EP_WORD_RE.search(text)
            if episode_match:
                episode = int(episode_match.group("episode"))
                if _valid_episode(episode):
                    episodes, confidence, evidence = (episode,), 0.94, "Episode keyword"
            else:
                pack_match = PACK_RANGE_RE.search(text)
                range_match = pack_match or (RANGE_RE.search(text) if (batch_hint or BATCH_RE.search(text)) else None)
                if range_match:
                    start, end = int(range_match.group("start")), int(range_match.group("end"))
                    if _valid_episode(start) and _valid_episode(end) and start < end and end - start <= 200:
                        episodes = tuple(range(start, end + 1))
                        confidence, evidence = 0.90, "explicit release pack range"
                else:
                    dash_match = DASH_EP_RE.search(text)
                    if dash_match:
                        episode = int(dash_match.group("episode"))
                        if _valid_episode(episode):
                            episodes, confidence, evidence = (episode,), 0.90, "explicit dash episode"
    is_batch = bool(batch_hint or BATCH_RE.search(text) or len(episodes) > 1)
    return ParsedTitle(season, episodes, is_batch, kind, classify_release(text), confidence, evidence)
