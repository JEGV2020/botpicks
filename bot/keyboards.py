from telegram import InlineKeyboardButton, InlineKeyboardMarkup


SPORTS = {
    "nba": {"label": "🏀 NBA", "display": "NBA"},
    "nfl": {"label": "🏈 NFL", "display": "NFL"},
    "mlb": {"label": "⚾ MLB", "display": "MLB"},
    "lmb": {"label": "🇲🇽 LMB", "display": "LMB"},
    "soccer": {"label": "⚽ Soccer", "display": "Soccer"},
    "fifa_world_cup": {"label": "🌎 FIFA World Cup", "display": "FIFA World Cup"},
    "tennis": {"label": "🎾 Tennis", "display": "Tennis"},
}


def sports_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🔥 Top 3 del día", callback_data="top3:daily")],
        [InlineKeyboardButton("📊 Resultados", callback_data="results:summary")],
        [InlineKeyboardButton("🚨 Alertas Smart Money", callback_data="alerts:smart_money")],
        [InlineKeyboardButton("🏆 Mi Leaderboard", callback_data="leaderboard:main")],
    ]
    rows.extend(
        [InlineKeyboardButton(config["label"], callback_data=f"sport:{key}")]
        for key, config in SPORTS.items()
    )
    return InlineKeyboardMarkup(rows)


def baseball_market_keyboard(sport_key: str) -> InlineKeyboardMarkup:
    label = "MLB" if sport_key == "mlb" else "LMB"
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🏆 Ganador del juego", callback_data=f"baseball:{sport_key}:winner")],
            [InlineKeyboardButton("📈 Over / Under carreras", callback_data=f"baseball:{sport_key}:over_under")],
            [InlineKeyboardButton(f"🔥 Todo {label}", callback_data=f"baseball:{sport_key}:all")],
            [InlineKeyboardButton("⬅️ Volver a deportes", callback_data="back:sports")],
        ]
    )


def games_keyboard(games: list[dict], sport_key: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    for game in games:
        label = game.get("title") or "Mercado sin título"
        if game.get("market_type") == "OVER_UNDER":
            label = f"{label} | Total {game.get('total_line') or ''}".strip()
        elif game.get("question") and game.get("question") != label:
            label = f"{label} | {game.get('question')}"
        if len(label) > 55:
            label = f"{label[:52]}..."
        rows.append(
            [
                InlineKeyboardButton(
                    label,
                    callback_data=f"game:{game['selection_id']}",
                )
            ]
        )

    rows.append([InlineKeyboardButton("⬅️ Volver a deportes", callback_data="back:sports")])
    rows.append([InlineKeyboardButton("🔄 Actualizar", callback_data=f"sport:{sport_key}")])
    return InlineKeyboardMarkup(rows)


def report_keyboard(sport_key: str | None = None) -> InlineKeyboardMarkup:
    rows = []
    if sport_key:
        rows.append([InlineKeyboardButton("⬅️ Volver a juegos", callback_data=f"sport:{sport_key}")])
    rows.append([InlineKeyboardButton("🏟 Elegir otro deporte", callback_data="back:sports")])
    return InlineKeyboardMarkup(rows)
