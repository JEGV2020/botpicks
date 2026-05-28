import os

from utils.helpers import safe_float


def probability_to_american_odds(probability: float | int | None) -> int | None:
    """Convert a Polymarket probability/price between 0 and 1 to American odds."""
    probability_value = safe_float(probability)
    if probability_value <= 0 or probability_value >= 1:
        return None
    if probability_value >= 0.5:
        return round(-100 * probability_value / (1 - probability_value))
    return round(100 * (1 - probability_value) / probability_value)


def american_odds_to_implied_probability(american_odds: int | float | None) -> float | None:
    odds = safe_float(american_odds)
    if odds == 0:
        return None
    if odds < 0:
        return abs(odds) / (abs(odds) + 100)
    return 100 / (odds + 100)


def is_odds_in_target_range(american_odds: int | float | None) -> bool:
    if american_odds is None:
        return False
    odds = safe_float(american_odds)
    min_odds = safe_float(os.getenv("MIN_AMERICAN_ODDS"), -220)
    max_odds = safe_float(os.getenv("MAX_AMERICAN_ODDS"), -180)
    lower = min(min_odds, max_odds)
    upper = max(min_odds, max_odds)
    return lower <= odds <= upper


def format_american_odds(american_odds: int | float | None) -> str:
    if american_odds is None:
        return "N/D"
    odds = round(safe_float(american_odds))
    return f"+{odds}" if odds > 0 else str(odds)
