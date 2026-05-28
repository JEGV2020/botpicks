import re
import unicodedata
from typing import Any

from utils.helpers import parse_json_value

MONEYLINE = "WINNER"
OVER_UNDER = "OVER_UNDER"
SPREAD = "SPREAD"
HANDICAP = "HANDICAP"
BOTH_TEAMS_SCORE = "BOTH_TEAMS_SCORE"
PROP = "PROP"
UNKNOWN = "UNKNOWN"

BASEBALL_SPORTS = {"mlb", "lmb"}
OVER_WORDS = {"over", "más de", "mas de", "above"}
UNDER_WORDS = {"under", "menos de", "below"}
DISALLOWED_OU_TERMS = {
    "home run",
    "homerun",
    "strikeout",
    "strikeouts",
    "hits",
    "rbi",
    "rbis",
    "stolen base",
    "walks",
    "pitcher",
    "player",
    "inning",
}


class MarketInterpreter:
    """Classifies and humanizes Polymarket sports markets."""

    @staticmethod
    def normalize_market_text(text: str | None) -> str:
        if not text:
            return ""
        normalized = unicodedata.normalize("NFKD", str(text))
        normalized = "".join(char for char in normalized if not unicodedata.combining(char))
        normalized = normalized.lower()
        normalized = re.sub(r"\s+", " ", normalized)
        return normalized.strip()

    @classmethod
    def detect_market_type(cls, market_or_text: dict[str, Any] | str, sport_key: str | None = None) -> str:
        text = cls._market_text(market_or_text)
        normalized = cls.normalize_market_text(text)

        if cls.is_over_under_market(market_or_text, sport_key=sport_key):
            return OVER_UNDER
        if "both teams to score" in normalized or "ambos equipos anotan" in normalized:
            return BOTH_TEAMS_SCORE
        if "spread" in normalized:
            return SPREAD
        if "handicap" in normalized:
            return HANDICAP
        if any(
            term in normalized
            for term in [
                "player",
                "pitcher",
                "strikeout",
                "hit a home run",
                "touchdown",
                "first inning",
                "match o/u",
                "total sets",
                "games total",
                " o/u ",
            ]
        ):
            return PROP
        if re.search(r"\bwill .+ win\b", normalized) or "winner" in normalized or "moneyline" in normalized:
            return MONEYLINE
        if re.search(r"\bvs\.?\b", normalized):
            return MONEYLINE
        return UNKNOWN

    @classmethod
    def is_over_under_market(cls, market_or_text: dict[str, Any] | str, sport_key: str | None = None) -> bool:
        text = cls.normalize_market_text(cls._market_text(market_or_text))
        if not cls.extract_total_line(text):
            return False
        if sport_key and sport_key.lower() not in BASEBALL_SPORTS:
            return False
        if any(term in text for term in DISALLOWED_OU_TERMS):
            return False

        has_total_language = any(
            term in text
            for term in [
                "total runs",
                "runs total",
                "total carreras",
                "carreras totales",
                "carreras",
                "runs",
                "o/u",
            ]
        )
        has_direction = any(term in text for term in OVER_WORDS | UNDER_WORDS)
        return has_total_language and has_direction

    @staticmethod
    def extract_total_line(text: str | None) -> float | None:
        if not text:
            return None
        match = re.search(r"(?<!\d)(\d{1,2}(?:[.,]\d)?)(?!\d)", str(text))
        if not match:
            return None
        try:
            return float(match.group(1).replace(",", "."))
        except ValueError:
            return None

    @classmethod
    def extract_over_under_direction(
        cls,
        outcome: str | None,
        market_question: str | None,
    ) -> str | None:
        outcome_text = cls.normalize_market_text(outcome)
        question_text = cls.normalize_market_text(market_question)

        if "over" in outcome_text or "mas de" in outcome_text or "más de" in outcome_text:
            return "OVER"
        if "under" in outcome_text or "menos de" in outcome_text:
            return "UNDER"

        question_is_over = any(term in question_text for term in OVER_WORDS)
        question_is_under = any(term in question_text for term in UNDER_WORDS)
        outcome_is_yes = outcome_text in {"yes", "si", "sí"}
        outcome_is_no = outcome_text == "no"

        if question_is_over and outcome_is_yes:
            return "OVER"
        if question_is_over and outcome_is_no:
            return "UNDER"
        if question_is_under and outcome_is_yes:
            return "UNDER"
        if question_is_under and outcome_is_no:
            return "OVER"
        return None

    @classmethod
    def humanize_over_under_market(
        cls,
        outcome: str | None,
        market_question: str | None,
    ) -> str:
        line = cls.extract_total_line(market_question)
        direction = cls.extract_over_under_direction(outcome, market_question)
        if not line or not direction:
            return outcome or "Resultado desconocido"
        line_text = f"{line:.1f}"
        if direction == "OVER":
            return f"📈 Más de {line_text} carreras"
        return f"📉 Menos de {line_text} carreras"

    @classmethod
    def humanize_outcome(
        cls,
        outcome: str | None,
        market_question: str | None,
        sport_key: str | None = None,
        market_type: str | None = None,
    ) -> str:
        market_type = market_type or cls.detect_market_type(market_question or "", sport_key=sport_key)
        if market_type == OVER_UNDER:
            return cls.humanize_over_under_market(outcome, market_question)

        normalized = cls.normalize_market_text(outcome)
        question = str(market_question or "")
        translated_question = cls.translate_binary_question(question)
        plain = cls.plain_binary_label(outcome or "", translated_question)
        if plain:
            return plain
        if normalized in {"yes", "si", "sí"}:
            return f"SÍ a este mercado: {translated_question}"
        if normalized == "no":
            return f"NO a este mercado: {translated_question}"
        return outcome or "Resultado desconocido"

    @classmethod
    def translate_binary_question(cls, question: str) -> str:
        clean_question = question.strip()
        if clean_question.startswith("¿"):
            return clean_question

        win_on_match = re.match(r"^Will (.+) win on (\d{4}-\d{2}-\d{2})\?$", clean_question)
        if win_on_match:
            team, date_text = win_on_match.groups()
            return f"¿{team} ganará el {date_text}?"

        win_match = re.match(r"^Will (.+) win\?$", clean_question)
        if win_match:
            return f"¿{win_match.group(1)} ganará?"

        beat_match = re.match(r"^Will (.+) beat (.+)\?$", clean_question)
        if beat_match:
            team, opponent = beat_match.groups()
            return f"¿{team} le ganará a {opponent}?"

        draw_match = re.match(r"^Will (.+) end in a draw\?$", clean_question)
        if draw_match:
            return f"¿{draw_match.group(1)} terminará en empate?"

        return clean_question

    @classmethod
    def plain_binary_label(cls, outcome: str, market_question: str) -> str | None:
        normalized = cls.normalize_market_text(outcome)
        if normalized not in {"yes", "si", "sí", "no"}:
            return None

        win_match = re.match(r"^¿(.+) ganará(?: el \d{4}-\d{2}-\d{2})?\?$", market_question)
        if win_match:
            team = win_match.group(1)
            return f"{team} gana" if normalized in {"yes", "si", "sí"} else f"{team} NO gana"

        beat_match = re.match(r"^¿(.+) le ganará a (.+)\?$", market_question)
        if beat_match:
            team, opponent = beat_match.groups()
            return (
                f"{team} le gana a {opponent}"
                if normalized in {"yes", "si", "sí"}
                else f"{team} NO le gana a {opponent}"
            )

        draw_match = re.match(r"^¿(.+) terminará en empate\?$", market_question)
        if draw_match:
            game_label = draw_match.group(1)
            return (
                f"{game_label} termina en empate"
                if normalized in {"yes", "si", "sí"}
                else f"{game_label} NO termina en empate"
            )

        return None

    @staticmethod
    def _market_text(market_or_text: dict[str, Any] | str) -> str:
        if isinstance(market_or_text, str):
            return market_or_text
        outcomes = parse_json_value(market_or_text.get("outcomes"), fallback=[])
        outcomes_text = " ".join(str(item) for item in outcomes) if isinstance(outcomes, list) else ""
        return " ".join(
            str(value or "")
            for value in [
                market_or_text.get("question"),
                market_or_text.get("title"),
                market_or_text.get("slug"),
                market_or_text.get("marketType"),
                outcomes_text,
            ]
        )
