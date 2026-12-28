from __future__ import annotations
import re
from dataclasses import dataclass
from .domain import EpisodeType, ReleaseKind

BLURAY_RE = re.compile(r"\b(?:bd(?:rip|remux)?|blu[ .-]?ray|bdrip|b25|uhd|remux)\b", re.I)
WEB_RE = re.compile(r"\b(?:web[ .-]?(?:dl|rip)?|amzn|amazon|nf|netflix|cr|crunchyroll|dsnp|disney\+?|hidive|bilibili|adn)\b", re.I)
SXXEYY_RE = re.compile(r"(?<![A-Za-z0-9])S(?P<season>\d{1,2})[ ._-]*E(?P<episode>\d{1,3})(?!\d)", re.I)
SEASON_EP_RE = re.compile(r"\bSeason\s*(?P<season>\d{1,2})\s*(?:[-,: ]*)Episode\s*(?P<episode>\d{1,3})\b", re.I)
EP_WORD_RE = re.compile(r"\b(?:episode|ep)\s*0*(?P<episode>\d{1,3})\b", re.I)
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
    if WEB_RE.search(title):
        return ReleaseKind.WEB
    return ReleaseKind.OTHER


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

    m = SXXEYY_RE.search(text)
    if m:
        season, ep = int(m.group("season")), int(m.group("episode"))
        episodes, confidence, evidence = (ep,), 0.99, "SxxEyy"
    else:
        m = SEASON_EP_RE.search(text)
        if m:
            season, ep = int(m.group("season")), int(m.group("episode"))
            episodes, confidence, evidence = (ep,), 0.98, "Season/ Episode phrase"
        else:
            sm = re.search(r"\bSeason\s*(\d{1,2})\b|\bS(\d{1,2})\b", text, re.I)
            if sm:
                season = int(next(x for x in sm.groups() if x is not None))
            em = EP_WORD_RE.search(text)
            if em:
                episodes, confidence, evidence = (int(em.group("episode")),), 0.94, "Episode keyword"
            else:
                rm = RANGE_RE.search(text) if (batch_hint or BATCH_RE.search(text)) else None
                if rm:
                    start, end = int(rm.group("start")), int(rm.group("end"))
                    if 0 < start < end <= 500 and end - start <= 200:
                        episodes = tuple(range(start, end + 1))
                        confidence, evidence = 0.88, "explicit range + batch hint"
    is_batch = bool(batch_hint or BATCH_RE.search(text) or len(episodes) > 1)
    return ParsedTitle(season, episodes, is_batch, kind, classify_release(text), confidence, evidence)
