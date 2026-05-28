import asyncio
import hashlib
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any

import requests

from services.market_interpreter import MONEYLINE, OVER_UNDER, MarketInterpreter
from utils.helpers import (
    coerce_list,
    parse_json_value,
    safe_float,
    today_utc_bounds,
    try_parse_datetime,
)

logger = logging.getLogger(__name__)


SPORT_QUERY_CONFIG = {
    "nba": {"tag_slugs": ["nba", "basketball"], "terms": ["nba", "basketball"]},
    "nfl": {"tag_slugs": ["nfl"], "terms": ["nfl"]},
    "mlb": {"tag_slugs": ["mlb", "baseball"], "terms": ["mlb", "baseball"]},
    "lmb": {
        "tag_slugs": ["baseball", "mlb"],
        "terms": [
            "Liga Mexicana de Beisbol",
            "Mexican Baseball League",
            "LMB",
            "Diablos Rojos",
            "Sultanes",
            "Toros de Tijuana",
            "Leones de Yucatan",
            "Acereros",
            "Algodoneros",
            "Pericos",
            "Tigres de Quintana Roo",
            "Mariachis",
            "Bravos de Leon",
        ],
    },
    "soccer": {"tag_slugs": ["soccer"], "terms": ["soccer"]},
    "fifa_world_cup": {
        "tag_slugs": ["soccer"],
        "terms": [
            "FIFA World Cup",
            "Copa Mundial FIFA",
            "Mundial",
            "World Cup",
            "Mexico",
            "México",
            "Argentina",
            "Brasil",
            "France",
            "Francia",
            "Spain",
            "España",
            "Germany",
            "Alemania",
            "USA",
            "United States",
        ],
    },
    "tennis": {"tag_slugs": ["tennis"], "terms": ["tennis"]},
}

MLB_TEAM_TERMS = [
    "yankees",
    "red sox",
    "dodgers",
    "padres",
    "mets",
    "braves",
    "cubs",
    "astros",
    "giants",
    "rangers",
    "phillies",
    "cardinals",
    "brewers",
    "mariners",
    "angels",
    "athletics",
    "orioles",
    "blue jays",
    "rays",
    "guardians",
    "tigers",
    "royals",
    "twins",
    "white sox",
    "marlins",
    "nationals",
    "pirates",
    "reds",
    "rockies",
    "diamondbacks",
]

NBA_TEAM_TERMS = [
    "hawks",
    "celtics",
    "nets",
    "hornets",
    "bulls",
    "cavaliers",
    "mavericks",
    "nuggets",
    "pistons",
    "warriors",
    "rockets",
    "pacers",
    "clippers",
    "lakers",
    "grizzlies",
    "heat",
    "bucks",
    "timberwolves",
    "pelicans",
    "knicks",
    "thunder",
    "magic",
    "76ers",
    "sixers",
    "suns",
    "trail blazers",
    "kings",
    "spurs",
    "raptors",
    "jazz",
    "wizards",
]

NFL_TEAM_TERMS = [
    "cardinals",
    "falcons",
    "ravens",
    "bills",
    "panthers",
    "bears",
    "bengals",
    "browns",
    "cowboys",
    "broncos",
    "lions",
    "packers",
    "texans",
    "colts",
    "jaguars",
    "chiefs",
    "raiders",
    "chargers",
    "rams",
    "dolphins",
    "vikings",
    "patriots",
    "saints",
    "giants",
    "jets",
    "eagles",
    "steelers",
    "49ers",
    "seahawks",
    "buccaneers",
    "titans",
    "commanders",
]

TENNIS_TERMS = [
    "tennis",
    "atp",
    "wta",
    "wimbledon",
    "roland garros",
    "us open",
    "australian open",
    "internazionali",
    "masters",
]

SOCCER_SLUG_PREFIXES = [
    "lal-",
    "epl-",
    "ucl-",
    "uel-",
    "uecl-",
    "mls-",
    "mex-",
    "liga-",
    "serie-",
    "ita-",
    "bund-",
    "ger-",
    "ligue-",
    "fra-",
    "eredivisie-",
    "ned-",
    "por-",
    "brasileirao-",
    "bra-",
    "arg-",
    "copa-",
    "libertadores-",
    "fifa-",
    "wc-",
    "world-cup-",
    "uefa-",
    "concacaf-",
]

SOCCER_TERMS = [
    "soccer",
    "premier league",
    "la liga",
    "serie a",
    "bundesliga",
    "ligue 1",
    "champions league",
    "europa league",
    "conference league",
    "copa libertadores",
    "liga mx",
    "mls",
    "fc ",
    " cf",
    "club atletico",
    "atletico",
    "athletic club",
    "real madrid",
    "barcelona",
    "osasuna",
    "celta",
    "levante",
    "villarreal",
    "valencia",
    "sevilla",
    "betis",
    "real sociedad",
    "getafe",
    "girona",
    "espanyol",
    "mallorca",
    "manchester",
    "arsenal",
    "liverpool",
    "chelsea",
    "tottenham",
    "newcastle",
    "aston villa",
    "bayern",
    "dortmund",
    "leverkusen",
    "psg",
    "marseille",
    "lyon",
    "monaco",
    "lille",
    "nice",
    "auxerre",
    "lens",
    "rennes",
    "nantes",
    "toulouse",
    "strasbourg",
    "montpellier",
    "juventus",
    "inter milan",
    "ac milan",
    "napoli",
    "roma",
    "lazio",
    "atalanta",
    "benfica",
    "porto",
    "sporting",
    "ajax",
    "psv",
    "feyenoord",
    "celtic",
    "rangers",
    "america",
    "chivas",
    "cruz azul",
    "tigres",
    "pumas",
    "monterrey",
    "pachuca",
    "toluca",
    "santos laguna",
    "inter miami",
    "lafc",
]

NON_SOCCER_TERMS = [
    "nba",
    "nfl",
    "mlb",
    "wnba",
    "basketball",
    "baseball",
    "tennis",
    "atp",
    "wta",
    "completed match",
    "set 1 winner",
    "assists o/u",
    "points o/u",
    "rebounds o/u",
    "strikeouts",
    "home run",
    "tweets",
    "elon musk",
    "ufc",
    "mma",
    "boxing",
    "cricket",
    "ipl",
    "counter-strike",
    "dota",
    "valorant",
    "league of legends",
]

LMB_TEAM_TERMS = [
    "diablos rojos",
    "sultanes",
    "toros de tijuana",
    "leones de yucatan",
    "leones de yucatán",
    "acereros",
    "algodoneros",
    "pericos",
    "tigres de quintana roo",
    "mariachis",
    "bravos de leon",
    "bravos de león",
]

DISALLOWED_NON_SPORT_TERMS = [
    "counter-strike",
    "map ",
    "bo3",
    "pgl",
    "dota",
    "league of legends",
    "valorant",
    "internazionali",
    "indian premier league",
]


class PolymarketClient:
    """Thin public API client for Gamma market discovery."""

    def __init__(
        self,
        gamma_api_url: str | None = None,
        timeout: int | None = None,
    ) -> None:
        self.gamma_api_url = (
            gamma_api_url
            or os.getenv("POLYMARKET_API_URL")
            or "https://gamma-api.polymarket.com"
        ).rstrip("/")
        self.timeout = timeout or int(os.getenv("REQUEST_TIMEOUT_SECONDS", "15"))
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "polymarket-sports-smart-money-bot/0.1"})

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.gamma_api_url}{path}"
        try:
            response = self.session.get(url, params=params or {}, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            logger.warning("Gamma API request failed: %s", exc)
            return None
        except ValueError:
            logger.warning("Gamma API returned non-JSON response", extra={"url": url})
            return None

    async def get_sport_events(
        self,
        sport_key: str,
        only_today: bool = True,
        market_filter: str = "winner",
    ) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._get_sport_events_sync, sport_key, only_today, market_filter)

    def _get_sport_events_sync(
        self,
        sport_key: str,
        only_today: bool = True,
        market_filter: str = "winner",
    ) -> list[dict[str, Any]]:
        config = SPORT_QUERY_CONFIG.get(sport_key)
        if not config:
            return []

        events: list[dict[str, Any]] = []
        seen: set[str] = set()
        start, end = today_utc_bounds()
        query_sets = [{"tag_slug": tag_slug} for tag_slug in config.get("tag_slugs", [])]
        query_sets.extend({"q": term} for term in config.get("terms", []))

        for query in query_sets:
            params = {
                "limit": 100,
                "closed": "false",
                "order": "volume",
                "ascending": "false",
            }
            params.update(query)
            if only_today:
                params.update(
                    {
                        "start_time_min": start.isoformat().replace("+00:00", "Z"),
                        "start_time_max": end.isoformat().replace("+00:00", "Z"),
                    }
                )

            payload = self._get("/events/keyset", params=params)
            for event in self._extract_events(payload):
                for normalized in self._normalize_event_markets(event, sport_key, market_filter):
                    if not normalized:
                        continue
                    if not self._matches_sport_terms(normalized, config, sport_key):
                        continue
                    if only_today and not self._is_today_event(normalized):
                        continue
                    key = normalized["selection_id"]
                    if key not in seen:
                        seen.add(key)
                        events.append(normalized)

        events.sort(
            key=lambda item: (
                safe_float(item.get("volume")),
                safe_float(item.get("liquidity")),
            ),
            reverse=True,
        )
        return events[:20]

    def get_sports_metadata(self) -> list[dict[str, Any]]:
        payload = self._get("/sports")
        return payload if isinstance(payload, list) else []

    async def get_market_by_id(self, market_id: str | int) -> dict[str, Any] | None:
        return await asyncio.to_thread(self.get_market_by_id_sync, market_id)

    def get_market_by_id_sync(self, market_id: str | int) -> dict[str, Any] | None:
        if not market_id:
            return None
        payload = self._get(f"/markets/{market_id}")
        return payload if isinstance(payload, dict) else None

    @staticmethod
    def _extract_events(payload: Any) -> list[dict[str, Any]]:
        if isinstance(payload, dict):
            events = payload.get("events")
            return events if isinstance(events, list) else []
        if isinstance(payload, list):
            return payload
        return []

    def _normalize_event(self, event: dict[str, Any], sport_key: str) -> dict[str, Any] | None:
        normalized = self._normalize_event_markets(event, sport_key, "winner")
        return normalized[0] if normalized else None

    def _normalize_event_markets(
        self,
        event: dict[str, Any],
        sport_key: str,
        market_filter: str = "winner",
    ) -> list[dict[str, Any]]:
        if event.get("closed") or event.get("archived"):
            return []

        markets = self._filter_markets(event.get("markets") or [], sport_key, market_filter)
        if not markets:
            return []

        normalized_markets: list[dict[str, Any]] = []
        for market in markets:
            condition_id = market.get("conditionId")
            if not condition_id:
                continue

            title = (
                event.get("title")
                or event.get("ticker")
                or market.get("question")
                or "Untitled sports market"
            )
            start_time = self._event_start_time(event, market)
            selection_seed = f"{event.get('id')}:{event.get('slug')}:{condition_id}:{market.get('id')}"
            selection_id = hashlib.sha1(selection_seed.encode("utf-8")).hexdigest()[:12]
            market_type = MarketInterpreter.detect_market_type(market, sport_key=sport_key)
            total_line = MarketInterpreter.extract_total_line(market.get("question"))

            normalized_markets.append(
                {
                    "selection_id": selection_id,
                    "sport_key": sport_key,
                    "event_id": event.get("id"),
                    "event_slug": event.get("slug"),
                    "title": title,
                    "subtitle": event.get("subtitle"),
                    "start_time": start_time.isoformat() if start_time else None,
                    "volume": safe_float(event.get("volume") or market.get("volume") or market.get("volumeNum")),
                    "liquidity": safe_float(
                        event.get("liquidity") or market.get("liquidity") or market.get("liquidityNum")
                    ),
                    "condition_id": condition_id,
                    "market_id": market.get("id"),
                    "market_slug": market.get("slug"),
                    "question": market.get("question"),
                    "market_type": market_type,
                    "total_line": total_line,
                    "outcomes": parse_json_value(market.get("outcomes"), fallback=[]),
                    "outcome_prices": parse_json_value(market.get("outcomePrices"), fallback=[]),
                    "clob_token_ids": parse_json_value(market.get("clobTokenIds"), fallback=[]),
                    "raw_market": market,
                }
            )
        return normalized_markets

    @staticmethod
    def _pick_primary_market(markets: list[dict[str, Any]]) -> dict[str, Any] | None:
        candidates = [
            market
            for market in markets
            if market.get("conditionId")
            and not market.get("closed")
            and not market.get("archived")
            and market.get("active", True)
        ]
        if not candidates:
            return None

        def market_score(market: dict[str, Any]) -> float:
            text = f"{market.get('question', '')} {market.get('marketType', '')}".lower()
            score = safe_float(market.get("volumeNum") or market.get("volume"))
            if "winner" in text or "moneyline" in text or " vs " in text:
                score += 1_000_000
            return score

        return max(candidates, key=market_score)

    @staticmethod
    def _filter_markets(
        markets: list[dict[str, Any]],
        sport_key: str,
        market_filter: str,
    ) -> list[dict[str, Any]]:
        candidates = [
            market
            for market in markets
            if market.get("conditionId")
            and not market.get("closed")
            and not market.get("archived")
            and market.get("active", True)
        ]
        if not candidates:
            return []

        filtered: list[dict[str, Any]] = []
        for market in candidates:
            market_type = MarketInterpreter.detect_market_type(market, sport_key=sport_key)
            if market_filter == "over_under" and market_type != OVER_UNDER:
                continue
            if market_filter == "winner" and market_type != MONEYLINE:
                continue
            if market_filter == "all" and market_type == "PROP":
                continue
            filtered.append(market)

        if not filtered and market_filter == "winner":
            primary_candidates = [
                market
                for market in candidates
                if MarketInterpreter.detect_market_type(market, sport_key=sport_key)
                not in {"PROP", "OVER_UNDER", "SPREAD", "HANDICAP", "BOTH_TEAMS_SCORE"}
            ]
            primary = PolymarketClient._pick_primary_market(primary_candidates)
            return [primary] if primary else []
        return filtered

    @staticmethod
    def _matches_sport_terms(
        normalized: dict[str, Any],
        config: dict[str, Any],
        sport_key: str,
    ) -> bool:
        text = MarketInterpreter.normalize_market_text(
            " ".join(
                str(value or "")
                for value in [
                    normalized.get("title"),
                    normalized.get("question"),
                    normalized.get("event_slug"),
                    normalized.get("market_slug"),
                ]
            )
        )
        slug = MarketInterpreter.normalize_market_text(normalized.get("market_slug"))
        if any(term in text for term in DISALLOWED_NON_SPORT_TERMS) and sport_key != "tennis":
            return False
        if sport_key == "nba":
            return PolymarketClient._contains_any_term(text, NBA_TEAM_TERMS) or "nba" in text
        if sport_key == "nfl":
            return PolymarketClient._contains_any_term(text, NFL_TEAM_TERMS) or "nfl" in text
        if sport_key == "tennis":
            return PolymarketClient._contains_any_term(text, TENNIS_TERMS)
        if sport_key == "mlb":
            return PolymarketClient._contains_any_term(text, MLB_TEAM_TERMS) or "mlb" in text or "baseball" in text
        if sport_key == "lmb":
            return PolymarketClient._contains_any_term(
                text,
                [MarketInterpreter.normalize_market_text(term) for term in LMB_TEAM_TERMS],
            )
        if sport_key == "soccer":
            return PolymarketClient._is_soccer_market(text, slug)
        if sport_key == "fifa_world_cup":
            terms = [MarketInterpreter.normalize_market_text(term) for term in config.get("terms", [])]
            return any(term and term in text for term in terms) and any(
                term in text for term in ["world cup", "mundial", "fifa", "copa mundial"]
            )
        if sport_key not in {"lmb", "fifa_world_cup"}:
            return True
        terms = [MarketInterpreter.normalize_market_text(term) for term in config.get("terms", [])]
        return any(term and term in text for term in terms)

    @staticmethod
    def _contains_any_term(text: str, terms: list[str]) -> bool:
        for term in terms:
            normalized = MarketInterpreter.normalize_market_text(term)
            if not normalized:
                continue
            pattern = rf"(?<![a-z0-9]){re.escape(normalized)}(?![a-z0-9])"
            if re.search(pattern, text):
                return True
        return False

    @staticmethod
    def _is_soccer_market(text: str, slug: str) -> bool:
        if any(term in text for term in NON_SOCCER_TERMS):
            return False
        if any(slug.startswith(prefix) for prefix in SOCCER_SLUG_PREFIXES):
            return True
        return PolymarketClient._contains_any_term(text, SOCCER_TERMS)

    @staticmethod
    def _event_start_time(event: dict[str, Any], market: dict[str, Any]) -> datetime | None:
        candidates = [
            market.get("gameStartTime"),
            market.get("startDateIso"),
            market.get("startDate"),
            event.get("startDate"),
            event.get("eventDate"),
            event.get("endDate"),
            market.get("endDateIso"),
            market.get("endDate"),
        ]
        for value in candidates:
            parsed = try_parse_datetime(value)
            if parsed:
                return parsed
        return None

    @staticmethod
    def _is_today_event(event: dict[str, Any]) -> bool:
        start, end = today_utc_bounds()
        start_time = try_parse_datetime(event.get("start_time"))
        if not start_time:
            return True
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        return start <= start_time <= end

    @staticmethod
    def normalize_outcomes(outcomes: Any) -> list[str]:
        return [str(item) for item in coerce_list(outcomes)]
