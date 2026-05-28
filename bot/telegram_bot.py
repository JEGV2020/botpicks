import asyncio
import logging
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler

from bot.handlers import (
    filtered_traders_command,
    handle_back,
    handle_alerts_button,
    handle_baseball_market_selection,
    handle_error,
    handle_game_selection,
    handle_leaderboard_button,
    handle_results_button,
    handle_sport_selection,
    handle_top3_daily,
    handle_traders_button,
    help_command,
    leaderboard_command,
    resultados_command,
    resultados_lmb_ou_command,
    resultados_mlb_ou_command,
    start,
    trader_profile_command,
    traders_command,
    wallets_command,
    alert_engine,
)
from services.results_tracker import ResultsTracker
from utils.helpers import setup_logging

logger = logging.getLogger(__name__)


def build_application(token: str) -> Application:
    application = ApplicationBuilder().token(token).post_init(start_background_jobs).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("resultados", resultados_command))
    application.add_handler(CommandHandler("resultados_mlb_ou", resultados_mlb_ou_command))
    application.add_handler(CommandHandler("resultados_lmb_ou", resultados_lmb_ou_command))
    application.add_handler(CommandHandler("leaderboard", leaderboard_command))
    application.add_handler(CommandHandler("traders", traders_command))
    application.add_handler(CommandHandler("trader", trader_profile_command))
    for command in [
        "traders_mlb",
        "traders_lmb",
        "traders_mlb_ou",
        "traders_lmb_ou",
        "traders_nba",
        "traders_nfl",
        "traders_soccer",
        "traders_fifa",
    ]:
        application.add_handler(CommandHandler(command, filtered_traders_command))
    for command in [
        "wallets_nba",
        "wallets_mlb",
        "wallets_lmb",
        "wallets_soccer",
        "wallets_fifa",
        "wallets_tennis",
        "wallets_nfl",
    ]:
        application.add_handler(CommandHandler(command, wallets_command))
    application.add_handler(CallbackQueryHandler(handle_top3_daily, pattern=r"^top3:daily$"))
    application.add_handler(CallbackQueryHandler(handle_results_button, pattern=r"^results:summary$"))
    application.add_handler(CallbackQueryHandler(handle_traders_button, pattern=r"^results:traders$"))
    application.add_handler(CallbackQueryHandler(handle_leaderboard_button, pattern=r"^leaderboard:main$"))
    application.add_handler(CallbackQueryHandler(handle_alerts_button, pattern=r"^alerts:smart_money$"))
    application.add_handler(CallbackQueryHandler(handle_baseball_market_selection, pattern=r"^baseball:"))
    application.add_handler(CallbackQueryHandler(handle_sport_selection, pattern=r"^sport:"))
    application.add_handler(CallbackQueryHandler(handle_game_selection, pattern=r"^game:"))
    application.add_handler(CallbackQueryHandler(handle_back, pattern=r"^back:sports$"))
    application.add_error_handler(handle_error)
    return application


async def start_background_jobs(application: Application) -> None:
    asyncio.create_task(daily_results_update_loop())
    asyncio.create_task(winning_trader_alert_loop(application))


async def daily_results_update_loop() -> None:
    tracker = ResultsTracker()
    mexico_tz = ZoneInfo("America/Mexico_City")
    while True:
        now = datetime.now(mexico_tz)
        next_run = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        sleep_seconds = max((next_run - now).total_seconds(), 60)
        logger.info("Next automatic results update: %s", next_run.isoformat())
        await asyncio.sleep(sleep_seconds)
        try:
            updated = await tracker.update_prediction_results()
            logger.info("Automatic results update finished. Updated predictions: %s", updated)
        except Exception:
            logger.exception("Automatic results update failed")


async def winning_trader_alert_loop(application: Application) -> None:
    if os.getenv("TRADER_ALERTS_ENABLED", "true").lower() != "true":
        logger.info("Winning trader alerts disabled")
        return

    interval = max(int(os.getenv("TRADER_ALERT_POLL_INTERVAL_SECONDS", "60")), 30)
    logger.info("Winning trader alert polling every %s seconds", interval)
    while True:
        await asyncio.sleep(interval)
        try:
            alerts = await alert_engine.monitor_winning_trader_activity(bot=application.bot)
            if alerts:
                logger.info("Winning trader alerts detected: %s", len(alerts))
        except Exception:
            logger.exception("Winning trader alert polling failed")


def main() -> None:
    load_dotenv()
    setup_logging()

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required. Add it to your .env file.")

    logger.info("Starting Telegram polling")
    application = build_application(token)
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
