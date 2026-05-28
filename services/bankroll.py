from utils.helpers import safe_float


def calculate_suggested_stake(bankroll: float | int | None, confidence_score: float | int | None) -> float:
    bankroll_value = max(safe_float(bankroll), 0.0)
    confidence = safe_float(confidence_score)
    if confidence >= 95:
        return bankroll_value * 0.03
    if confidence >= 90:
        return bankroll_value * 0.02
    return 0.0


def format_mxn_amount(amount: float | int | None) -> str:
    return f"${safe_float(amount):,.0f} MXN"
