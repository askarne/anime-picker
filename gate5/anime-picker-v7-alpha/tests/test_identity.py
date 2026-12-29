import pytest

from anime_picker.domain import ExternalId
from anime_picker.identity import IdentityQuery, IdentityResolver, normalize_title
from anime_picker.providers.anilist import AniListCandidate, AniListRelation, AniListTitle


def candidate(anilist_id, *, title="Fullmetal Alchemist", english="Fullmetal Alchemist", synonyms=(), year=2003, fmt="TV", ids=None, relations=()):
    return AniListCandidate(
        anilist_id=anilist_id,
        external_ids=tuple(ids or [ExternalId("anilist", str(anilist_id))]),
        title=AniListTitle(romaji=title, english=english, native="鋼の錬金術師", user_preferred=english),
        synonyms=tuple(synonyms), format=fmt, status="FINISHED", season_year=year,
        episodes=51, country_of_origin="JP", relations=tuple(relations),
    )


def test_normalize_title_handles_unicode_punctuation_and_spacing():
    assert normalize_title("  Fullmetal—Alchemist!! ") == "fullmetal alchemist"
    assert normalize_title("鋼の錬金術師") == "鋼の錬金術師"


def test_exact_title_year_and_format_recommend_but_do_not_confirm():
    resolver = IdentityResolver()
    result = resolver.resolve(IdentityQuery(title="Fullmetal Alchemist", year=2003, format="TV"), [
        candidate(1, year=2003), candidate(2, title="Other Show", english="Other Show", year=2003)
    ])
    assert result.status == "NEEDS_CONFIRMATION"
    assert result.recommended_anilist_id == 1
    assert result.ranked[0].score >= 0.9


def test_equal_title_candidates_are_ambiguous():
    result = IdentityResolver().resolve(IdentityQuery(title="Fullmetal Alchemist"), [
        candidate(1, year=2003), candidate(2, year=2009)
    ])
    # Exact title ties without disambiguating metadata must not auto-pick.
    assert result.status == "AMBIGUOUS"
    assert result.recommended_anilist_id is None


def test_year_mismatch_reduces_score_and_can_prevent_match():
    result = IdentityResolver().resolve(IdentityQuery(title="Fullmetal Alchemist", year=2022), [candidate(1, year=2003)])
    assert result.status == "NO_MATCH"
    assert result.ranked[0].score < 0.72
    assert "season year differs" in result.ranked[0].reasons


def test_synonym_is_considered_for_title_matching():
    result = IdentityResolver().resolve(IdentityQuery(title="Hagane no Renkinjutsushi"), [
        candidate(1, title="Fullmetal Alchemist", synonyms=("Hagane no Renkinjutsushi",))
    ])
    assert result.status == "NEEDS_CONFIRMATION"


def test_explicit_anilist_id_is_authoritative():
    result = IdentityResolver().resolve(IdentityQuery(external_ids=(ExternalId("anilist", "2"),)), [candidate(1), candidate(2)])
    assert result.status == "NEEDS_CONFIRMATION"
    assert len(result.ranked) == 1
    assert result.recommended_anilist_id == 2
    assert result.ranked[0].score == 1.0


def test_multiple_explicit_ids_must_all_match_same_candidate():
    result = IdentityResolver().resolve(IdentityQuery(external_ids=(
        ExternalId("anilist", "1"), ExternalId("mal", "999")
    )), [candidate(1, ids=(ExternalId("anilist", "1"), ExternalId("mal", "100")))])
    assert result.status == "NO_MATCH"
    assert not result.ranked


def test_explicit_id_mismatch_does_not_fall_back_to_title():
    result = IdentityResolver().resolve(IdentityQuery(
        title="Fullmetal Alchemist", external_ids=(ExternalId("anilist", "999"),)
    ), [candidate(1)])
    assert result.status == "NO_MATCH"


def test_confirmation_creates_namespaced_identity_and_keeps_relations():
    sequel = AniListRelation("SEQUEL", 2, "ANIME", "TV", AniListTitle(english="Brotherhood"))
    source = candidate(1, ids=(ExternalId("anilist", "1"), ExternalId("mal", "100")), relations=(sequel,))
    resolver = IdentityResolver()
    result = resolver.resolve(IdentityQuery(title="Fullmetal Alchemist", year=2003, format="TV"), [source])
    confirmation = resolver.confirm(result, 1)
    assert confirmation.confirmed_by == "user"
    assert confirmation.identity.identity_key == "anilist:1"
    assert {item.namespace for item in confirmation.identity.external_ids} == {"anilist", "mal"}
    assert confirmation.identity.relations[0].relation_type == "SEQUEL"


def test_confirmation_rejects_candidate_outside_resolution():
    resolver = IdentityResolver()
    result = resolver.resolve(IdentityQuery(title="Fullmetal Alchemist"), [candidate(1)])
    with pytest.raises(ValueError, match="not part"):
        resolver.confirm(result, 999)


def test_confirmation_rejects_no_match():
    resolver = IdentityResolver()
    result = resolver.resolve(IdentityQuery(title="No Such Anime"), [candidate(1)])
    with pytest.raises(ValueError, match="NO_MATCH"):
        resolver.confirm(result, 1)


def test_duplicate_external_id_namespace_is_rejected():
    with pytest.raises(ValueError, match="one explicit ID"):
        IdentityQuery(external_ids=(ExternalId("mal", "1"), ExternalId("MAL", "2")))

def test_single_word_franchise_query_does_not_score_sequels_as_partial_exact_matches():
    resolver = IdentityResolver()
    original = candidate(
        10,
        title="Sousou no Frieren",
        english="Frieren Beyond Journey's End",
        year=2023,
    )
    sequel = candidate(
        11,
        title="Sousou no Frieren 2nd Season",
        english="Frieren Beyond Journey's End Season 2",
        year=2026,
    )
    result = resolver.resolve(IdentityQuery(title="Frieren"), [original, sequel])
    scores = {item.candidate.anilist_id: item.score for item in result.ranked}
    assert scores[10] == 0.48
    assert scores[11] == 0.28
    assert "sequel marker detected" in " ".join(
        reason for item in result.ranked if item.candidate.anilist_id == 11
        for reason in item.reasons
    )

