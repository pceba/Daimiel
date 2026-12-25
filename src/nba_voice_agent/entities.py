"""Deterministic NBA Entity Resolver with ES/EN nicknames, STT typo tolerance, and coreference."""

from __future__ import annotations

import difflib
import re
import unicodedata

from nba_voice_agent.schemas import ResolvedEntities


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


# All 30 NBA franchises: canonical full name per abbreviation
TEAM_FULL_NAMES: dict[str, str] = {
    "ATL": "Atlanta Hawks",
    "BOS": "Boston Celtics",
    "BKN": "Brooklyn Nets",
    "CHA": "Charlotte Hornets",
    "CHI": "Chicago Bulls",
    "CLE": "Cleveland Cavaliers",
    "DAL": "Dallas Mavericks",
    "DEN": "Denver Nuggets",
    "DET": "Detroit Pistons",
    "GSW": "Golden State Warriors",
    "HOU": "Houston Rockets",
    "IND": "Indiana Pacers",
    "LAC": "LA Clippers",
    "LAL": "Los Angeles Lakers",
    "MEM": "Memphis Grizzlies",
    "MIA": "Miami Heat",
    "MIL": "Milwaukee Bucks",
    "MIN": "Minnesota Timberwolves",
    "NOP": "New Orleans Pelicans",
    "NYK": "New York Knicks",
    "OKC": "Oklahoma City Thunder",
    "ORL": "Orlando Magic",
    "PHI": "Philadelphia 76ers",
    "PHX": "Phoenix Suns",
    "POR": "Portland Trail Blazers",
    "SAC": "Sacramento Kings",
    "SAS": "San Antonio Spurs",
    "TOR": "Toronto Raptors",
    "UTA": "Utah Jazz",
    "WAS": "Washington Wizards",
}

# Unambiguous NBA abbreviations safe to match case-insensitively (never Spanish/English words)
_CASE_INSENSITIVE_TEAM_ABBRS: frozenset[str] = frozenset(
    {"BOS", "BKN", "DAL", "GSW", "LAC", "LAL", "NYK", "OKC", "PHI", "PHX", "SAS"}
)

# Normalized team aliases (cities, nicknames, Spanish phrasings) -> 3-letter NBA code
TEAM_ALIASES: dict[str, str] = {
    # ATL
    "atlanta hawks": "ATL",
    "atlanta": "ATL",
    "los hawks": "ATL",
    "hawks": "ATL",
    # BOS
    "boston celtics": "BOS",
    "boston": "BOS",
    "los celtics": "BOS",
    "celtics": "BOS",
    "los celtas": "BOS",
    "celtas": "BOS",
    # BKN
    "brooklyn nets": "BKN",
    "brooklyn": "BKN",
    "los nets": "BKN",
    "nets": "BKN",
    # CHA
    "charlotte hornets": "CHA",
    "charlotte": "CHA",
    "los hornets": "CHA",
    "hornets": "CHA",
    # CHI
    "chicago bulls": "CHI",
    "chicago": "CHI",
    "los bulls": "CHI",
    "bulls": "CHI",
    # CLE
    "cleveland cavaliers": "CLE",
    "cleveland": "CLE",
    "los cavaliers": "CLE",
    "cavaliers": "CLE",
    "los cavs": "CLE",
    "cavs": "CLE",
    # DAL
    "dallas mavericks": "DAL",
    "dallas": "DAL",
    "los mavericks": "DAL",
    "mavericks": "DAL",
    "los mavs": "DAL",
    "mavs": "DAL",
    # DEN
    "denver nuggets": "DEN",
    "denver": "DEN",
    "los nuggets": "DEN",
    "nuggets": "DEN",
    # DET
    "detroit pistons": "DET",
    "detroit": "DET",
    "los pistons": "DET",
    "pistons": "DET",
    # GSW
    "golden state warriors": "GSW",
    "golden state": "GSW",
    "gs warriors": "GSW",
    "los warriors": "GSW",
    "warriors": "GSW",
    "dubs": "GSW",
    # HOU
    "houston rockets": "HOU",
    "houston": "HOU",
    "los rockets": "HOU",
    "rockets": "HOU",
    # IND
    "indiana pacers": "IND",
    "indiana": "IND",
    "los pacers": "IND",
    "pacers": "IND",
    # LAC
    "los angeles clippers": "LAC",
    "la clippers": "LAC",
    "los clippers": "LAC",
    "clippers": "LAC",
    # LAL
    "los angeles lakers": "LAL",
    "la lakers": "LAL",
    "los lakers": "LAL",
    "lakers": "LAL",
    # MEM
    "memphis grizzlies": "MEM",
    "memphis": "MEM",
    "los grizzlies": "MEM",
    "grizzlies": "MEM",
    # MIA
    "miami heat": "MIA",
    "miami": "MIA",
    "el heat": "MIA",
    "los heat": "MIA",
    "heat": "MIA",
    # MIL
    "milwaukee bucks": "MIL",
    "milwaukee": "MIL",
    "los bucks": "MIL",
    "bucks": "MIL",
    # MIN
    "minnesota timberwolves": "MIN",
    "minnesota": "MIN",
    "los timberwolves": "MIN",
    "timberwolves": "MIN",
    "los wolves": "MIN",
    "wolves": "MIN",
    "twolves": "MIN",
    "t-wolves": "MIN",
    # NOP
    "new orleans pelicans": "NOP",
    "new orleans": "NOP",
    "nueva orleans": "NOP",
    "los pelicans": "NOP",
    "pelicans": "NOP",
    "pels": "NOP",
    # NYK
    "new york knicks": "NYK",
    "new york": "NYK",
    "nueva york": "NYK",
    "los knicks": "NYK",
    "knicks": "NYK",
    # OKC
    "oklahoma city thunder": "OKC",
    "oklahoma city": "OKC",
    "oklahoma": "OKC",
    "okc thunder": "OKC",
    "los thunder": "OKC",
    "el thunder": "OKC",
    "thunder": "OKC",
    # ORL
    "orlando magic": "ORL",
    "orlando": "ORL",
    "el magic": "ORL",
    "los magic": "ORL",
    "magic": "ORL",
    # PHI
    "philadelphia 76ers": "PHI",
    "philadelphia": "PHI",
    "filadelfia": "PHI",
    "philly": "PHI",
    "los sixers": "PHI",
    "los 76ers": "PHI",
    "sixers": "PHI",
    "76ers": "PHI",
    # PHX
    "phoenix suns": "PHX",
    "phoenix": "PHX",
    "los suns": "PHX",
    "suns": "PHX",
    # POR
    "portland trail blazers": "POR",
    "portland": "POR",
    "trail blazers": "POR",
    "los blazers": "POR",
    "blazers": "POR",
    # SAC
    "sacramento kings": "SAC",
    "sacramento": "SAC",
    "los kings": "SAC",
    "kings": "SAC",
    # SAS
    "san antonio spurs": "SAS",
    "san antonio": "SAS",
    "los spurs": "SAS",
    "spurs": "SAS",
    # TOR
    "toronto raptors": "TOR",
    "toronto": "TOR",
    "los raptors": "TOR",
    "raptors": "TOR",
    # UTA
    "utah jazz": "UTA",
    "utah": "UTA",
    "el jazz": "UTA",
    "los jazz": "UTA",
    "jazz": "UTA",
    # WAS
    "washington wizards": "WAS",
    "washington": "WAS",
    "los wizards": "WAS",
    "wizards": "WAS",
}

# Star player nicknames, Spanish phrasings, and common STT mis-transcriptions
PLAYER_ALIASES: dict[str, str] = {
    # Victor Wembanyama
    "victor wembanyama": "Victor Wembanyama",
    "wembanyama": "Victor Wembanyama",
    "wemby": "Victor Wembanyama",
    "buen manana": "Victor Wembanyama",
    "wenbanyama": "Victor Wembanyama",
    # Nikola Jokic
    "nikola jokic": "Nikola Jokic",
    "jokic": "Nikola Jokic",
    "joker": "Nikola Jokic",
    "yokic": "Nikola Jokic",
    "yokich": "Nikola Jokic",
    # Luka Doncic
    "luka doncic": "Luka Doncic",
    "luka": "Luka Doncic",
    "doncic": "Luka Doncic",
    "luca doncic": "Luka Doncic",
    "donchich": "Luka Doncic",
    # Shai Gilgeous-Alexander
    "shai gilgeous-alexander": "Shai Gilgeous-Alexander",
    "shai gilgeous alexander": "Shai Gilgeous-Alexander",
    "gilgeous-alexander": "Shai Gilgeous-Alexander",
    "gilgeous alexander": "Shai Gilgeous-Alexander",
    "shai": "Shai Gilgeous-Alexander",
    "sga": "Shai Gilgeous-Alexander",
    # Giannis Antetokounmpo
    "giannis antetokounmpo": "Giannis Antetokounmpo",
    "antetokounmpo": "Giannis Antetokounmpo",
    "giannis": "Giannis Antetokounmpo",
    "greek freak": "Giannis Antetokounmpo",
    "anteto": "Giannis Antetokounmpo",
    "yanis": "Giannis Antetokounmpo",
    # LeBron James
    "lebron james": "LeBron James",
    "lebron": "LeBron James",
    "bron": "LeBron James",
    "king james": "LeBron James",
    # Anthony Davis
    "anthony davis": "Anthony Davis",
    "davis": "Anthony Davis",
    "ad": "Anthony Davis",
    "la ceja": "Anthony Davis",
    # Stephen Curry
    "stephen curry": "Stephen Curry",
    "steph curry": "Stephen Curry",
    "steph": "Stephen Curry",
    "curry": "Stephen Curry",
    "chef curry": "Stephen Curry",
    "stef": "Stephen Curry",
    # Jayson Tatum
    "jayson tatum": "Jayson Tatum",
    "jason tatum": "Jayson Tatum",
    "tatum": "Jayson Tatum",
    # Jaylen Brown
    "jaylen brown": "Jaylen Brown",
    "jaylen": "Jaylen Brown",
    "jb": "Jaylen Brown",
    # Jalen Brunson
    "jalen brunson": "Jalen Brunson",
    "brunson": "Jalen Brunson",
    # Karl-Anthony Towns
    "karl-anthony towns": "Karl-Anthony Towns",
    "karl anthony towns": "Karl-Anthony Towns",
    "towns": "Karl-Anthony Towns",
    "kat": "Karl-Anthony Towns",
    # Joel Embiid
    "joel embiid": "Joel Embiid",
    "embiid": "Joel Embiid",
    "embid": "Joel Embiid",
    # Tyrese Maxey
    "tyrese maxey": "Tyrese Maxey",
    "maxey": "Tyrese Maxey",
    "maxi": "Tyrese Maxey",
    # Damian Lillard (bare "dame" handled carefully for ES imperative collision)
    "damian lillard": "Damian Lillard",
    "dame lillard": "Damian Lillard",
    "dame time": "Damian Lillard",
    "lillard": "Damian Lillard",
    # Kyrie Irving
    "kyrie irving": "Kyrie Irving",
    "kyrie": "Kyrie Irving",
    "irving": "Kyrie Irving",
    # De'Aaron Fox
    "de'aaron fox": "De'Aaron Fox",
    "deaaron fox": "De'Aaron Fox",
    "fox": "De'Aaron Fox",
    # Jamal Murray
    "jamal murray": "Jamal Murray",
    "murray": "Jamal Murray",
    # Jimmy Butler
    "jimmy butler": "Jimmy Butler",
    "butler": "Jimmy Butler",
    # Jalen Williams
    "jalen williams": "Jalen Williams",
    "jdub": "Jalen Williams",
    "j-dub": "Jalen Williams",
    # Additional star players
    "anthony edwards": "Anthony Edwards",
    "ant man": "Anthony Edwards",
    "kevin durant": "Kevin Durant",
    "durant": "Kevin Durant",
    "kd": "Kevin Durant",
    "devin booker": "Devin Booker",
    "booker": "Devin Booker",
    "donovan mitchell": "Donovan Mitchell",
    "spida": "Donovan Mitchell",
    "tyrese haliburton": "Tyrese Haliburton",
    "haliburton": "Tyrese Haliburton",
    "chet holmgren": "Chet Holmgren",
    "holmgren": "Chet Holmgren",
    "chet": "Chet Holmgren",
    "kristaps porzingis": "Kristaps Porzingis",
    "porzingis": "Kristaps Porzingis",
    "derrick white": "Derrick White",
    "austin reaves": "Austin Reaves",
    "reaves": "Austin Reaves",
    "paolo banchero": "Paolo Banchero",
    "banchero": "Paolo Banchero",
    "bam adebayo": "Bam Adebayo",
    "adebayo": "Bam Adebayo",
    "trae young": "Trae Young",
    "ja morant": "Ja Morant",
    "morant": "Ja Morant",
    "domantas sabonis": "Domantas Sabonis",
    "sabonis": "Domantas Sabonis",
    "kawhi leonard": "Kawhi Leonard",
    "kawhi": "Kawhi Leonard",
    "james harden": "James Harden",
    "harden": "James Harden",
    "draymond green": "Draymond Green",
    "klay thompson": "Klay Thompson",
}

# Spanish verb "dame" ("give me") guard: do not confuse with Damian Lillard
_SPANISH_DAME_OBJECT_RE = re.compile(
    r"\bdame\s+(?:el|la|los|las|un|una|unos|unas|ese|esa|eso|su|sus|mas|todo|lo|"
    r"info|informacion|datos|detalles|numeros|resumen|reporte|estadisticas|stats|"
    r"algo|como|que|cuantos|cuantas|cuales|un\s+resumen)\b"
)
_SPANISH_CONTEXT_RE = re.compile(
    r"\b(?:anoche|ayer|hoy|partido|partidos|resumen|estadisticas|triples|rebotes|"
    r"asistencias|puntos|cuarto|lesiones|noticias|como|quien|cuantos|por\s+que)\b"
)

# Coreference cue patterns (Spanish + English)
_PLAYER_COREF_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("él", re.compile(r"(?<!\w)él(?!\w)", re.IGNORECASE)),
    ("ella", re.compile(r"\bella\b")),
    ("su/sus", re.compile(r"\b(?:su|sus)\s+(?:tiro|tiros|triples|porcentaje|eficiencia|estadisticas|numeros|partido|actuacion|linea|box\s*score|ts|efg|puntos|rebotes|asistencias|minutos|plus\s*minus|equipo)\b")),
    ("y de tres", re.compile(r"\by\s+(?:de\s+tres|en\s+triples|triples|en\s+tiros|en\s+el\s+ultimo\s+cuarto|en\s+el\s+clutch|cuantos|cuantas|como\s+tiro|sus\s+triples|su\s+eficiencia)\b")),
    ("cómo tiró", re.compile(r"\b(?:como\s+tiro|cuantos\s+puntos|cuantos\s+rebotes|cuantas\s+asistencias|cuantos\s+triples|que\s+porcentaje\s+tuvo)\b")),
    ("he/his/him", re.compile(r"\b(?:he|his|him|himself)\b")),
    ("she/her", re.compile(r"\b(?:she|her)\b")),
    ("what about his", re.compile(r"\b(?:what\s+about\s+(?:his|her|him)|how\s+did\s+(?:he|she)|and\s+from\s+(?:three|3|deep)|and\s+in\s+the\s+(?:fourth|4th|clutch))\b")),
]

_TEAM_GAME_COREF_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ese partido", re.compile(r"\b(?:ese\s+partido|ese\s+juego|esa\s+victoria|esa\s+derrota|el\s+partido\s+anterior|ese\s+encuentro)\b")),
    ("ellos", re.compile(r"\b(?:ellos|ellas|su\s+equipo|sus\s+rivales)\b")),
    ("en el último cuarto", re.compile(r"\b(?:en\s+el\s+ultimo\s+cuarto|en\s+el\s+clutch|en\s+el\s+cierre|los\s+cuatro\s+factores|por\s+que\s+(?:ganaron|perdieron)|como\s+les\s+fue)\b")),
    ("they/their/them", re.compile(r"\b(?:they|their|them)\b")),
    ("that game", re.compile(r"\b(?:that\s+game|that\s+matchup|in\s+the\s+fourth|in\s+the\s+4th|in\s+the\s+clutch|four\s+factors|why\s+did\s+they|how\s+did\s+they)\b")),
]

_EXPLICIT_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

# Domain/common words excluded from fuzzy player name matching
_FUZZY_SKIP_WORDS: frozenset[str] = frozenset(
    {
        "anoche",
        "partido",
        "partidos",
        "resumen",
        "estadisticas",
        "triples",
        "rebotes",
        "asistencias",
        "puntos",
        "cuarto",
        "ultimo",
        "clutch",
        "lesion",
        "lesiones",
        "noticias",
        "eficiencia",
        "rating",
        "factores",
        "cuatro",
        "ganaron",
        "perdieron",
        "mejores",
        "jugadores",
        "equipo",
        "equipos",
        "minutos",
        "perdidas",
        "robos",
        "tapones",
        "morning",
        "briefing",
        "tonight",
        "yesterday",
        "points",
        "rebounds",
        "assists",
        "shooting",
        "efficiency",
        "quarter",
        "fourth",
        "injuries",
        "injury",
        "report",
        "factors",
        "players",
        "standings",
        "scores",
        "games",
        "against",
        "about",
        "between",
        "through",
        "without",
        "another",
        "better",
        "because",
        "history",
        "season",
        "playoffs",
        "record",
        "streak",
    }
)


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


class NBAEntityResolver:
    """Deterministic NBA team, player, date, and multi-turn coreference resolver."""

    def __init__(self, known_players: list[str] | None = None) -> None:
        self._known_players: list[str] = list(known_players or [])

        # Canonical player catalog (aliases + dynamic known players)
        self._canonical_players: dict[str, str] = {}
        for full_name in set(PLAYER_ALIASES.values()) | set(self._known_players):
            self._canonical_players[_normalize(full_name)] = full_name

        # Dynamic unique surname lookup for known_players (length >= 5)
        self._dynamic_aliases: dict[str, str] = dict(PLAYER_ALIASES)
        surname_counts: dict[str, list[str]] = {}
        for full_name in self._known_players:
            norm_full = _normalize(full_name)
            self._dynamic_aliases[norm_full] = full_name
            parts = norm_full.split()
            if len(parts) >= 2 and len(parts[-1]) >= 5:
                surname_counts.setdefault(parts[-1], []).append(full_name)
        for surname, owners in surname_counts.items():
            if len(owners) == 1 and surname not in self._dynamic_aliases:
                self._dynamic_aliases[surname] = owners[0]

        # Precompile alias regexes longest-first so multi-word phrases match before fragments
        self._team_alias_patterns: list[tuple[str, str, re.Pattern[str]]] = [
            (alias, code, re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)"))
            for alias, code in sorted(
                TEAM_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True
            )
        ]
        self._player_alias_patterns: list[tuple[str, str, re.Pattern[str]]] = [
            (alias, canonical, re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)"))
            for alias, canonical in sorted(
                self._dynamic_aliases.items(), key=lambda kv: len(kv[0]), reverse=True
            )
        ]

        # Precompile naive exact-match patterns (for enabled=False ablation)
        self._naive_team_full_patterns: list[tuple[str, str, re.Pattern[str]]] = [
            (full_name, code, re.compile(rf"(?<!\w){re.escape(_normalize(full_name))}(?!\w)"))
            for code, full_name in TEAM_FULL_NAMES.items()
        ]
        self._naive_player_full_patterns: list[tuple[str, str, re.Pattern[str]]] = [
            (norm_name, canonical, re.compile(rf"(?<!\w){re.escape(norm_name)}(?!\w)"))
            for norm_name, canonical in sorted(
                self._canonical_players.items(), key=lambda kv: len(kv[0]), reverse=True
            )
        ]

        # Candidate keys for fuzzy STT typo recovery (length >= 6)
        self._fuzzy_candidates: dict[str, str] = {
            k: v
            for k, v in self._dynamic_aliases.items()
            if len(k) >= 6 and k not in _FUZZY_SKIP_WORDS
        }

    def _extract_date_ref(self, text: str, norm_text: str, enabled: bool) -> str | None:
        m = _EXPLICIT_DATE_RE.search(text)
        if m:
            return m.group(1)
        if not enabled:
            return None
        if re.search(r"\b(?:anoche|last\s+night|pasada\s+noche)\b", norm_text):
            return "last_night"
        if re.search(r"\b(?:ayer|yesterday)\b", norm_text):
            return "yesterday"
        if re.search(r"\b(?:hoy|today|esta\s+noche|tonight)\b", norm_text):
            return "today"
        if re.search(r"\b(?:esta\s+semana|this\s+week)\b", norm_text):
            return "this_week"
        return None

    def _resolve_naive(self, text: str, norm_text: str) -> ResolvedEntities:
        """Ablation baseline: exact 3-letter uppercase team codes & exact full names only."""
        teams: list[str] = []
        players: list[str] = []
        raw_matches: dict[str, str] = {}

        # Exact uppercase 3-letter NBA abbreviations
        for tok in re.findall(r"\b[A-Z]{3}\b", text):
            if tok in TEAM_FULL_NAMES:
                teams.append(tok)
                raw_matches[tok] = tok

        # Exact full team names
        for full_name, code, pattern in self._naive_team_full_patterns:
            if pattern.search(norm_text):
                teams.append(code)
                raw_matches[full_name] = code

        # Exact full player names
        for norm_name, canonical, pattern in self._naive_player_full_patterns:
            if pattern.search(norm_text):
                players.append(canonical)
                raw_matches[norm_name] = canonical

        return ResolvedEntities(
            teams=_dedupe_preserve(teams),
            players=_dedupe_preserve(players),
            date_ref=self._extract_date_ref(text, norm_text, enabled=False),
            used_coreference=False,
            raw_matches=raw_matches,
        )

    def _fuzzy_match_players(
        self, norm_text: str, already_found: set[str], raw_matches: dict[str, str]
    ) -> list[str]:
        """Recover STT-garbled player names via difflib close matches."""
        if not self._fuzzy_candidates:
            return []

        words = re.findall(r"[a-z]+", norm_text)
        keys = list(self._fuzzy_candidates.keys())
        matched: list[str] = []

        # Build 2-grams (full names) and single long tokens (distinctive surnames)
        probes: list[tuple[str, float]] = []
        for i in range(len(words) - 1):
            w1, w2 = words[i], words[i + 1]
            if w1 in _FUZZY_SKIP_WORDS or w2 in _FUZZY_SKIP_WORDS:
                continue
            phrase = f"{w1} {w2}"
            if len(phrase) >= 8:
                probes.append((phrase, 0.84))
        for w in words:
            if len(w) >= 7 and w not in _FUZZY_SKIP_WORDS and w not in TEAM_ALIASES:
                probes.append((w, 0.85))

        for probe, cutoff in probes:
            if probe in self._dynamic_aliases or probe in TEAM_ALIASES:
                continue
            close = difflib.get_close_matches(probe, keys, n=1, cutoff=cutoff)
            if not close:
                continue
            hit_key = close[0]
            canonical = self._fuzzy_candidates[hit_key]
            # Avoid matching a single word against a two-word full name unless very close
            if " " not in probe and " " in hit_key:
                continue
            if canonical not in already_found:
                already_found.add(canonical)
                matched.append(canonical)
                raw_matches[f"fuzzy:{probe}"] = canonical

        return matched

    def resolve(
        self,
        text: str,
        last_teams: list[str] | None = None,
        last_players: list[str] | None = None,
        enabled: bool = True,
    ) -> ResolvedEntities:
        """Resolve NBA teams, players, dates, and multi-turn coreferences from text."""
        norm_text = _normalize(text)
        if not enabled:
            return self._resolve_naive(text, norm_text)

        teams: list[str] = []
        players: list[str] = []
        raw_matches: dict[str, str] = {}

        # 1. Team abbreviations: uppercase matches all 30; lowercase only unambiguous codes
        for tok in re.findall(r"\b[A-Z]{3}\b", text):
            if tok in TEAM_FULL_NAMES:
                teams.append(tok)
                raw_matches[tok] = tok

        for tok in re.findall(r"\b[a-z]{3}\b", norm_text):
            upper = tok.upper()
            if upper in _CASE_INSENSITIVE_TEAM_ABBRS and upper not in teams:
                teams.append(upper)
                raw_matches[tok] = upper

        # 2. Team aliases (cities, nicknames, Spanish phrasings)
        for alias, code, pattern in self._team_alias_patterns:
            if pattern.search(norm_text):
                if code not in teams:
                    teams.append(code)
                raw_matches.setdefault(alias, code)

        # 3. Player aliases (nicknames, full names, STT variants)
        for alias, canonical, pattern in self._player_alias_patterns:
            if pattern.search(norm_text):
                if canonical not in players:
                    players.append(canonical)
                raw_matches.setdefault(alias, canonical)

        # Special handling for "dame" (Damian Lillard vs Spanish imperative "dame" = "give me")
        if "Damian Lillard" not in players and re.search(r"\bdame\b", norm_text):
            is_spanish_imperative = bool(_SPANISH_DAME_OBJECT_RE.search(norm_text)) or (
                norm_text.strip().startswith("dame ")
                and bool(_SPANISH_CONTEXT_RE.search(norm_text))
            )
            if not is_spanish_imperative:
                players.append("Damian Lillard")
                raw_matches["dame"] = "Damian Lillard"

        # 4. Fuzzy player matching for STT spelling errors
        fuzzy_players = self._fuzzy_match_players(norm_text, set(players), raw_matches)
        players.extend(fuzzy_players)

        # 5. Multi-turn coreference resolution
        used_coreference = False
        has_player_cue: str | None = None
        for label, pat in _PLAYER_COREF_PATTERNS:
            target = text if label == "él" else norm_text
            if pat.search(target):
                has_player_cue = label
                break

        has_team_game_cue: str | None = None
        for label, pat in _TEAM_GAME_COREF_PATTERNS:
            if pat.search(norm_text):
                has_team_game_cue = label
                break

        if not players and last_players and (has_player_cue or (not teams and has_team_game_cue)):
            players = _dedupe_preserve(list(last_players))
            used_coreference = True
            cue_label = has_player_cue or has_team_game_cue or "context"
            raw_matches[f"coref:{cue_label}"] = ", ".join(players)
        elif (
            len(players) == 1
            and last_players
            and re.search(
                r"\b(?:comparal[oa]|compara(?:lo|la)|compare\s+(?:him|her)|frente\s+a\s+el|contra\s+el|con\s+el|vs\.?\s+him)\b",
                norm_text,
            )
        ):
            prior_player = next((p for p in last_players if p != players[0]), None)
            if prior_player:
                players = [prior_player, players[0]]
                used_coreference = True
                raw_matches["coref:compare"] = prior_player

        if not teams and last_teams and (has_team_game_cue or (not players and has_player_cue)):
            teams = _dedupe_preserve(list(last_teams))
            used_coreference = True
            cue_label = has_team_game_cue or has_player_cue or "context"
            raw_matches.setdefault(f"coref_team:{cue_label}", ", ".join(teams))
        elif not teams and last_teams and used_coreference and players:
            # Carry team context alongside resolved player coreference when no team was named
            teams = _dedupe_preserve(list(last_teams))

        return ResolvedEntities(
            teams=_dedupe_preserve(teams),
            players=_dedupe_preserve(players),
            date_ref=self._extract_date_ref(text, norm_text, enabled=True),
            used_coreference=used_coreference,
            raw_matches=raw_matches,
        )
