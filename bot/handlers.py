import logging

from telegram import Update
from telegram.ext import ContextTypes

from bot.keyboards import SPORTS, baseball_market_keyboard, games_keyboard, report_keyboard, sports_keyboard
from db.database import SessionLocal
from db.models import AlertSubscription
from services.alert_engine import AlertEngine
from services.internal_leaderboard import InternalLeaderboardService
from services.leaderboard import LeaderboardService
from services.market_interpreter import OVER_UNDER
from services.polymarket import PolymarketClient
from services.results_tracker import ResultsTracker, SPORT_LABELS
from services.smart_money import SmartMoneyEngine
from services.wallet_performance import WalletPerformanceService
from services.wallet_tracker import WalletTracker

logger = logging.getLogger(__name__)

polymarket_client = PolymarketClient()
leaderboard_service = LeaderboardService()
wallet_tracker = WalletTracker()
smart_money_engine = SmartMoneyEngine()
results_tracker = ResultsTracker(polymarket_client=polymarket_client)
wallet_performance = WalletPerformanceService()
internal_leaderboard = InternalLeaderboardService()
alert_engine = AlertEngine(
    polymarket_client=polymarket_client,
    leaderboard_service=leaderboard_service,
    wallet_tracker=wallet_tracker,
    smart_money_engine=smart_money_engine,
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat:
        _register_chat_for_alerts(str(update.effective_chat.id))
    text = (
        "Bienvenido a Polymarket Sports Smart Money Bot.\n\n"
        "Elige un deporte, revisa el Top 3 del día, alertas o resultados históricos. "
        "Todo es informativo: no se hacen apuestas ni se conectan wallets."
    )
    if update.message:
        await update.message.reply_text(text, reply_markup=sports_keyboard())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "Usa /start y elige una opción.\n\n"
        "El bot solo revisa datos públicos de Polymarket. No hace apuestas, "
        "no conecta wallets y no ejecuta trading."
    )
    if update.message:
        await update.message.reply_text(text, reply_markup=sports_keyboard())


async def handle_back(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return

    await query.answer()
    await query.edit_message_text(
        "Elige un deporte para revisar los mercados activos de hoy.",
        reply_markup=sports_keyboard(),
    )


async def handle_sport_selection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()
    sport_key = query.data.split(":", 1)[1]
    sport = SPORTS.get(sport_key)
    if not sport:
        await query.edit_message_text("Ese deporte todavía no está soportado.", reply_markup=sports_keyboard())
        return

    if sport_key in {"mlb", "lmb"}:
        await query.edit_message_text(
            f"{sport['label']}\n¿Qué quieres analizar?",
            reply_markup=baseball_market_keyboard(sport_key),
        )
        return

    await _show_games_for_sport(query, context, sport_key=sport_key, market_filter="winner")


async def handle_baseball_market_selection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()
    _, sport_key, market_filter = query.data.split(":", 2)
    await _show_games_for_sport(query, context, sport_key=sport_key, market_filter=market_filter)


async def _show_games_for_sport(
    query,
    context: ContextTypes.DEFAULT_TYPE,
    sport_key: str,
    market_filter: str,
) -> None:
    sport = SPORTS.get(sport_key)
    if not sport:
        await query.edit_message_text("Ese deporte todavía no está soportado.", reply_markup=sports_keyboard())
        return

    market_label = {
        "winner": "ganador del juego",
        "over_under": "Over / Under carreras",
        "all": "todos los mercados principales",
    }.get(market_filter, "mercados")
    await query.edit_message_text(f"Buscando {market_label} de {sport['display']} disponibles hoy...")

    try:
        games = await polymarket_client.get_sport_events(
            sport_key=sport_key,
            only_today=True,
            market_filter=market_filter,
        )
    except Exception:
        logger.exception("Failed to fetch sport events", extra={"sport": sport_key})
        await query.edit_message_text(
            "Polymarket no devolvió mercados deportivos en este momento. Intenta de nuevo más tarde.",
            reply_markup=sports_keyboard(),
        )
        return

    if not games:
        custom_message = None
        if sport_key == "lmb":
            custom_message = "No encontré mercados activos de LMB por ahora."
        elif sport_key == "fifa_world_cup":
            custom_message = "No encontré mercados activos de FIFA World Cup por ahora."
        await query.edit_message_text(
            custom_message
            or (
                f"No encontré juegos activos de {sport['display']} para hoy en Polymarket.\n\n"
                "Puedes actualizar más tarde o elegir otro deporte."
            ),
            reply_markup=sports_keyboard(),
        )
        return

    stored_games = context.bot_data.setdefault("games", {})
    for game in games:
        stored_games[game["selection_id"]] = game

    await query.edit_message_text(
        f"Encontré juegos de {sport['display']}. Elige uno para analizar el Smart Money:",
        reply_markup=games_keyboard(games, sport_key),
    )


async def handle_game_selection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()
    selection_id = query.data.split(":", 1)[1]
    game = context.bot_data.get("games", {}).get(selection_id)
    if not game:
        await query.edit_message_text(
            "Esa selección expiró. Elige el deporte otra vez.",
            reply_markup=sports_keyboard(),
        )
        return

    condition_id = game.get("condition_id")
    if not condition_id:
        await query.edit_message_text(
            "Este mercado no tiene el identificador necesario para revisar posiciones.",
            reply_markup=report_keyboard(game.get("sport_key")),
        )
        return

    await query.edit_message_text(
        "Revisando el leaderboard deportivo y cruzando wallets top con este mercado..."
    )

    try:
        top_traders = await leaderboard_service.get_top_traders(
            category="SPORTS",
            time_period="MONTH",
            order_by="PNL",
            limit=25,
        )
        active_positions = await wallet_tracker.detect_top_trader_positions(
            condition_id=condition_id,
            top_traders=top_traders,
        )
        report = smart_money_engine.build_report(game=game, active_positions=active_positions)
        if report["positions"]:
            await results_tracker.save_prediction(smart_money_engine.build_prediction_payload(report))
        text = smart_money_engine.format_telegram_report(report)
    except Exception:
        logger.exception("Failed to build smart money report", extra={"condition_id": condition_id})
        text = (
            "Polymarket devolvió datos incompletos para este mercado en este momento.\n\n"
            "No pude generar el reporte, pero el bot sigue funcionando."
        )

    await query.edit_message_text(
        text,
        reply_markup=report_keyboard(game.get("sport_key")),
        disable_web_page_preview=True,
    )


async def handle_top3_daily(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return

    await query.answer()
    await query.edit_message_text(
        "Buscando las mejores señales Smart Money del día en todos los deportes..."
    )

    try:
        opportunities = await smart_money_engine.get_top_3_daily_opportunities(
            polymarket_client=polymarket_client,
            leaderboard_service=leaderboard_service,
            wallet_tracker=wallet_tracker,
        )
        if opportunities:
            await results_tracker.save_top3_predictions(opportunities)
        text = smart_money_engine.format_top3_report(opportunities)
    except Exception:
        logger.exception("Failed to build Top 3 daily report")
        text = (
            "No pude generar el Top 3 del día en este momento. "
            "Polymarket puede estar devolviendo datos incompletos."
        )

    await query.edit_message_text(
        text,
        reply_markup=sports_keyboard(),
        disable_web_page_preview=True,
    )


async def handle_alerts_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return

    await query.answer()
    if update.effective_chat:
        _register_chat_for_alerts(str(update.effective_chat.id))
    await query.edit_message_text("Buscando alertas Smart Money activas...")
    try:
        alerts = await alert_engine.get_smart_money_alerts()
        text = alert_engine.format_alerts(alerts)
    except Exception:
        logger.exception("Failed to build smart money alerts")
        text = "No pude generar alertas Smart Money en este momento."
    await query.edit_message_text(text, reply_markup=sports_keyboard(), disable_web_page_preview=True)


async def handle_results_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return

    await query.answer()
    await query.edit_message_text("Actualizando resultados pendientes y preparando resumen...")
    text = await _results_summary_text()
    await query.edit_message_text(text, reply_markup=sports_keyboard())


async def handle_traders_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return

    await query.answer()
    await query.edit_message_text("Actualizando Mi Leaderboard interno...")
    text = await _leaderboard_text()
    await query.edit_message_text(text, reply_markup=sports_keyboard())


async def handle_leaderboard_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return

    await query.answer()
    await query.edit_message_text("Actualizando Mi Leaderboard interno...")
    text = await _leaderboard_text()
    await query.edit_message_text(text, reply_markup=sports_keyboard())


async def resultados_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    sport = context.args[0].lower() if context.args else None
    if sport == "fifa":
        sport = "fifa_world_cup"
    if sport and sport not in SPORT_LABELS:
        valid = ", ".join(SPORT_LABELS.keys())
        await update.message.reply_text(f"Deporte no válido. Usa uno de estos: {valid}")
        return

    if sport:
        text = await _results_by_sport_text(sport)
    else:
        text = await _results_summary_text()

    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def resultados_mlb_ou_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = await _results_by_market_type_text("mlb", OVER_UNDER)
    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def resultados_lmb_ou_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = await _results_by_market_type_text("lmb", OVER_UNDER)
    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def traders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = await _leaderboard_text()
    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def leaderboard_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = await _leaderboard_text()
    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def filtered_traders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    command = update.message.text.split()[0].replace("/", "").lower()
    filters = {
        "traders_mlb": ("mlb", None),
        "traders_lmb": ("lmb", None),
        "traders_mlb_ou": ("mlb", OVER_UNDER),
        "traders_lmb_ou": ("lmb", OVER_UNDER),
        "traders_nba": ("nba", None),
        "traders_nfl": ("nfl", None),
        "traders_soccer": ("soccer", None),
        "traders_fifa": ("fifa_world_cup", None),
    }
    sport, market_type = filters.get(command, (None, None))
    text = await _leaderboard_text(sport=sport, market_type=market_type)
    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def trader_profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Escribe la wallet así: /trader 0x123...", reply_markup=sports_keyboard())
        return
    wallet = context.args[0].strip()
    try:
        await results_tracker.update_prediction_results()
        profile = await internal_leaderboard.get_trader_profile(wallet)
        text = internal_leaderboard.format_trader_profile(profile)
    except Exception:
        logger.exception("Failed to build trader profile", extra={"wallet": wallet})
        text = "No pude consultar ese perfil de trader en este momento."
    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def wallets_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    command = update.message.text.split()[0].replace("/", "").lower()
    sport = command.replace("wallets_", "")
    if sport == "fifa":
        sport = "fifa_world_cup"
    text = await _wallets_by_sport_text(sport)
    await update.message.reply_text(text, reply_markup=sports_keyboard())


async def _results_summary_text() -> str:
    try:
        await results_tracker.update_prediction_results()
        summary = await results_tracker.get_results_summary()
        return results_tracker.format_results_summary(summary)
    except Exception:
        logger.exception("Failed to build results summary")
        return "No pude consultar resultados en este momento. Intenta de nuevo más tarde."


async def _results_by_sport_text(sport: str) -> str:
    try:
        await results_tracker.update_prediction_results()
        summary = await results_tracker.get_results_by_sport(sport)
        return results_tracker.format_results_by_sport(summary)
    except Exception:
        logger.exception("Failed to build sport results", extra={"sport": sport})
        return "No pude consultar resultados de ese deporte en este momento."


async def _results_by_market_type_text(sport: str, market_type: str) -> str:
    try:
        await results_tracker.update_prediction_results()
        summary = await results_tracker.get_results_by_market_type(sport, market_type)
        return results_tracker.format_results_by_market_type(summary)
    except Exception:
        logger.exception("Failed to build market type results", extra={"sport": sport, "market_type": market_type})
        return "No pude consultar resultados de ese tipo de mercado en este momento."


async def _leaderboard_text(sport: str | None = None, market_type: str | None = None) -> str:
    try:
        await results_tracker.update_prediction_results()
        data = await internal_leaderboard.get_top_internal_traders(
            sport=sport,
            market_type=market_type,
            limit=10,
        )
        return internal_leaderboard.format_leaderboard(data)
    except Exception:
        logger.exception("Failed to build internal leaderboard")
        return "No pude consultar Mi Leaderboard en este momento."


async def _traders_summary_text() -> str:
    try:
        await results_tracker.update_prediction_results()
        summary = await results_tracker.get_trader_results_summary()
        return results_tracker.format_trader_results_summary(summary)
    except Exception:
        logger.exception("Failed to build trader results")
        return "No pude consultar el reporte de traders en este momento."


async def _wallets_by_sport_text(sport: str) -> str:
    labels = {
        "nba": "NBA",
        "mlb": "MLB",
        "lmb": "LMB",
        "soccer": "Soccer",
        "fifa_world_cup": "FIFA World Cup",
        "tennis": "Tennis",
        "nfl": "NFL",
    }
    try:
        await wallet_performance.update_wallet_sport_stats()
        wallets = await wallet_performance.get_top_wallets_by_sport(sport=sport, limit=10)
    except Exception:
        logger.exception("Failed to build wallet ranking", extra={"sport": sport})
        return "No pude consultar el ranking de wallets en este momento."

    label = labels.get(sport, sport.upper())
    if not wallets:
        return f"Aún no tengo suficiente historial para generar ranking de wallets en {label}."

    lines = [f"🔥 TOP {label} WALLETS"]
    for index, wallet in enumerate(wallets, start=1):
        name = wallet.get("username") or _short_wallet(wallet.get("wallet_address"))
        lines.extend(
            [
                "",
                f"{index}. {name}",
                f"Wallet: {_short_wallet(wallet.get('wallet_address'))}",
                f"Tipo mercado: {wallet.get('market_type')}",
                f"Win Rate: {wallet['win_rate']:.1f}%",
                f"ROI: {wallet['roi_estimated']:+.1f}%",
                f"Picks: {wallet['total_picks']}",
            ]
        )
    return "\n".join(lines)


def _short_wallet(wallet: str | None) -> str:
    if not wallet:
        return "wallet desconocida"
    if len(wallet) <= 12:
        return wallet
    return f"{wallet[:6]}...{wallet[-4:]}"


def _register_chat_for_alerts(chat_id: str) -> None:
    try:
        with SessionLocal() as db:
            existing = (
                db.query(AlertSubscription)
                .filter(AlertSubscription.telegram_chat_id == chat_id)
                .first()
            )
            if existing:
                existing.is_active = True
            else:
                db.add(AlertSubscription(telegram_chat_id=chat_id, min_score=7.0, is_active=True))
            db.commit()
    except Exception:
        logger.exception("No se pudo registrar chat para alertas")


async def handle_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled Telegram error", exc_info=context.error)
