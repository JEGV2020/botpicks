from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query

from bot.keyboards import SPORTS
from services.leaderboard import LeaderboardService
from services.polymarket import PolymarketClient
from services.smart_money import SmartMoneyEngine
from services.wallet_tracker import WalletTracker
from utils.helpers import setup_logging

load_dotenv()
setup_logging()

app = FastAPI(
    title="Polymarket Sports Smart Money Bot API",
    version="0.1.0",
    description="Public-data MVP for sports smart money analysis on Polymarket.",
)

polymarket_client = PolymarketClient()
leaderboard_service = LeaderboardService()
wallet_tracker = WalletTracker()
smart_money_engine = SmartMoneyEngine()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/sports")
async def sports() -> dict[str, Any]:
    return {"sports": SPORTS}


@app.get("/sports/{sport_key}/games")
async def games(sport_key: str, only_today: bool = True) -> dict[str, Any]:
    if sport_key not in SPORTS:
        raise HTTPException(status_code=404, detail="Unsupported sport")
    items = await polymarket_client.get_sport_events(sport_key=sport_key, only_today=only_today)
    return {"sport": sport_key, "games": items}


@app.get("/markets/{condition_id}/smart-money")
async def smart_money_report(
    condition_id: str,
    game_title: str = Query(default="Mercado seleccionado"),
    top_limit: int = Query(default=25, ge=1, le=50),
) -> dict[str, Any]:
    top_traders = await leaderboard_service.get_top_traders(
        category="SPORTS",
        time_period="MONTH",
        order_by="PNL",
        limit=top_limit,
    )
    active_positions = await wallet_tracker.detect_top_trader_positions(
        condition_id=condition_id,
        top_traders=top_traders,
    )
    game = {"title": game_title, "condition_id": condition_id}
    return smart_money_engine.build_report(game=game, active_positions=active_positions)
