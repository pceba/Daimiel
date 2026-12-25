"""Unit tests for NBAEntityResolver, verify_grounding, sanitize_for_voice, and sentence splitter."""

from __future__ import annotations

import pytest

from nba_voice_agent.entities import NBAEntityResolver
from nba_voice_agent.schemas import ToolCallRecord
from nba_voice_agent.verifier import sanitize_for_voice, split_into_sentences, verify_grounding


@pytest.fixture(scope="module")
def resolver() -> NBAEntityResolver:
    return NBAEntityResolver(
        known_players=[
            "Victor Wembanyama",
            "Nikola Jokic",
            "Jayson Tatum",
            "Shai Gilgeous-Alexander",
            "Giannis Antetokounmpo",
            "Stephen Curry",
            "Luka Doncic",
            "Damian Lillard",
            "Joel Embiid",
        ]
    )


# ---------------------------------------------------------------------------
# NBAEntityResolver Tests
# ---------------------------------------------------------------------------


def test_spanish_and_english_team_aliases(resolver: NBAEntityResolver) -> None:
    es_res = resolver.resolve("¿Cómo quedaron los celtas contra Nueva York anoche?")
    assert es_res.teams == ["BOS", "NYK"]
    assert es_res.date_ref == "last_night"

    en_res = resolver.resolve("Compare Golden State Warriors and Filadelfia 76ers")
    assert set(en_res.teams) == {"GSW", "PHI"}

    spurs_res = resolver.resolve("Los spurs frente al thunder ayer")
    assert set(spurs_res.teams) == {"SAS", "OKC"}
    assert spurs_res.date_ref == "yesterday"


def test_uppercase_guard_for_colliding_spanish_words(resolver: NBAEntityResolver) -> None:
    # Lowercase Spanish "por" and "mil" must NEVER match Portland or Milwaukee
    safe = resolver.resolve("por favor dame mil razones por las que ganaron anoche")
    assert "POR" not in safe.teams
    assert "MIL" not in safe.teams

    # Explicit uppercase 3-letter NBA abbreviations MUST match
    explicit = resolver.resolve("¿Qué pasó entre POR y MIL anoche?")
    assert explicit.teams == ["POR", "MIL"]


@pytest.mark.parametrize(
    ("query", "expected_player"),
    [
        ("How did Wemby play last night?", "Victor Wembanyama"),
        ("¿Cuántos rebotes bajó Joker?", "Nikola Jokic"),
        ("SGA clutch stats vs Spurs", "Shai Gilgeous-Alexander"),
        ("Greek Freak highlights", "Giannis Antetokounmpo"),
        ("¿Cuántos triples metió Steph?", "Stephen Curry"),
        ("Luka box score last night", "Luka Doncic"),
    ],
)
def test_star_nicknames_resolution(
    resolver: NBAEntityResolver, query: str, expected_player: str
) -> None:
    res = resolver.resolve(query)
    assert expected_player in res.players


def test_stt_typo_buen_manana_and_fuzzy_recovery(resolver: NBAEntityResolver) -> None:
    stt_res = resolver.resolve("¿Cuántos tapones puso buen mañana anoche?")
    assert "Victor Wembanyama" in stt_res.players

    fuzzy_res = resolver.resolve("Estadísticas de Wembanyamma ayer")
    assert "Victor Wembanyama" in fuzzy_res.players


def test_spanish_imperative_dame_guard(resolver: NBAEntityResolver) -> None:
    imperative_1 = resolver.resolve("Dame el resumen de anoche")
    assert "Damian Lillard" not in imperative_1.players

    imperative_2 = resolver.resolve("Dame los números de los Celtics")
    assert "Damian Lillard" not in imperative_2.players
    assert "BOS" in imperative_2.teams

    # English nickname / explicit Dame Time MUST still match Damian Lillard
    lillard_1 = resolver.resolve("How many assists did Dame have?")
    assert "Damian Lillard" in lillard_1.players

    lillard_2 = resolver.resolve("¿Cómo jugó Dame Time?")
    assert "Damian Lillard" in lillard_2.players


def test_multi_turn_coreference_player_and_team(resolver: NBAEntityResolver) -> None:
    turn2_player = resolver.resolve(
        "¿Y cómo tiró él de tres?",
        last_teams=["BOS"],
        last_players=["Jayson Tatum"],
    )
    assert turn2_player.used_coreference is True
    assert turn2_player.players == ["Jayson Tatum"]
    assert turn2_player.teams == ["BOS"]

    turn2_team = resolver.resolve(
        "Why did they win in the fourth quarter?",
        last_teams=["DEN"],
        last_players=["Nikola Jokic"],
    )
    assert turn2_team.used_coreference is True
    assert turn2_team.teams == ["DEN"]


def test_naive_ablation_mode_skips_nicknames_and_coreference(
    resolver: NBAEntityResolver,
) -> None:
    nick_res = resolver.resolve("Wemby y Joker anoche", enabled=False)
    assert nick_res.players == []
    assert nick_res.date_ref is None
    assert nick_res.used_coreference is False

    coref_res = resolver.resolve(
        "¿Y cómo tiró él de tres?",
        last_teams=["DEN"],
        last_players=["Nikola Jokic"],
        enabled=False,
    )
    assert coref_res.players == []
    assert coref_res.teams == []
    assert coref_res.used_coreference is False

    # Naive mode still matches exact full names and uppercase 3-letter codes
    exact_res = resolver.resolve("Nikola Jokic vs BOS", enabled=False)
    assert exact_res.players == ["Nikola Jokic"]
    assert exact_res.teams == ["BOS"]


# ---------------------------------------------------------------------------
# Grounding Verifier & Voice Sanitizer Tests
# ---------------------------------------------------------------------------


def _sample_tool_records() -> list[ToolCallRecord]:
    return [
        ToolCallRecord(
            tool_name="get_game_box_score",
            success=True,
            row_count=2,
            output={
                "found": True,
                "game": {"home_score": 124, "away_score": 121},
                "players": [
                    {
                        "player_name": "Jayson Tatum",
                        "points": 38,
                        "rebounds": 9,
                        "assists": 6,
                        "ts_pct": 0.684,
                    }
                ],
            },
        )
    ]


def test_verify_grounding_passes_exact_stats() -> None:
    answer = (
        "Boston ganó 124 a 121 con 38 puntos, 9 rebotes y 6 asistencias de Jayson Tatum."
    )
    result = verify_grounding(answer, _sample_tool_records())
    assert result.passed is True
    assert result.unverified_numbers == []
    assert result.voice_style_issues == []
    assert 38.0 in result.checked_numbers


def test_verify_grounding_passes_float_tolerance_and_ratio_to_pct() -> None:
    # Tool output has ts_pct=0.684; answer expresses 68.4% and contextual numbers (Q4, 76ers)
    answer = (
        "En Q4 frente a los 76ers, Tatum cerró con 68.4% de eficiencia y 38 puntos "
        "en los últimos 5 partidos con tiros de 3."
    )
    result = verify_grounding(answer, _sample_tool_records())
    assert result.passed is True
    assert result.unverified_numbers == []

    # Also verify slight float rounding tolerance (68.5% vs 68.4%)
    rounded = verify_grounding("Eficiencia de 68.5% con 38 puntos.", _sample_tool_records())
    assert rounded.passed is True


def test_verify_grounding_catches_hallucinated_integer_points() -> None:
    hallucinated = "Jayson Tatum anotó 45 puntos en la victoria 124 a 121 de Boston."
    result = verify_grounding(hallucinated, _sample_tool_records())
    assert result.passed is False
    assert 45.0 in result.unverified_numbers


def test_verify_grounding_flags_voice_style_issues() -> None:
    bad_style = (
        "# Resumen NBA\n"
        "- **Tatum**: 38 puntos\n"
        "| Player | PTS |\n"
        "| --- | --- |\n"
        "| Tatum | 38 |\n"
        "Más info en https://example.com/nba"
    )
    result = verify_grounding(bad_style, _sample_tool_records(), max_spoken_words=10)
    assert "markdown_header" in result.voice_style_issues
    assert "bullet_list" in result.voice_style_issues
    assert "markdown_emphasis" in result.voice_style_issues
    assert "markdown_table" in result.voice_style_issues
    assert "contains_url" in result.voice_style_issues
    assert any(issue.startswith("too_long:") for issue in result.voice_style_issues)


def test_sanitize_for_voice_strips_markdown_and_formats_scores() -> None:
    raw_es = "## Resumen\n- **Boston** ganó 124-121 a [Knicks](https://espn.com). Ver https://nba.com"
    clean_es = sanitize_for_voice(raw_es, language="es")
    assert "**" not in clean_es
    assert "#" not in clean_es
    assert "https://" not in clean_es
    assert "124 a 121" in clean_es
    assert "Knicks" in clean_es

    raw_en = "**Celtics** edged the Knicks 124-121 in overtime."
    clean_en = sanitize_for_voice(raw_en, language="en")
    assert "**" not in clean_en
    assert "124 to 121" in clean_en


def test_split_into_sentences_preserves_decimals_and_abbreviations() -> None:
    text = (
        "Nikola Jokic posted 68.4% TS against L.A. vs. Anthony Davis. "
        "Tim Hardaway Jr. added 14 points! ¿Qué pasó en Boston?"
    )
    sentences = split_into_sentences(text)
    assert len(sentences) == 3
    assert "68.4%" in sentences[0]
    assert "vs." in sentences[0]
    assert "L.A." in sentences[0]
    assert "Jr." in sentences[1]
    assert sentences[2] == "¿Qué pasó en Boston?"
