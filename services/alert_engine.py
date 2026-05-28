import asyncio
import hashlib
import logging
import os
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_

from db.database import SessionLocal, init_db
from db.models import AlertSubscription, TraderAlert
from services.bankroll import calculate_suggested_stake, format_mxn_amount
from services.internal_leaderboard import InternalLeaderboardService
from services.market_interpreter import UNKNOWN, MarketInterpreter
from services.odds_utils import (
    american_odds_to_implied_probability,
    format_american_odds,
    probability_to_american_odds,
)
from services.polymarket import PolymarketClient, SPORT_QUERY_CONFIG
from utils.helpers import safe_float, short_wallet, try_parse_datetime

logger = logging.getLogger(__name__)

SUPPORTED_ALERT_SPORTS = {"nba", "nfl", "mlb", "lmb", "soccer", "fifa_world_cup", "tennis"}


class AlertEngine:
    """Generates Smart Money alerts and winning-trader watchlist notifications."""

    def __init__(self, polymarket_client, leaderboard_service, wallet_tracker, smart_money_engine) -> None:
        init_db()
        self.polymarket_client = polymarket_client
        self.leaderboard_service = leaderboard_service
        self.wallet_tracker = wallet_tracker
        self.smart_money_engine = smart_money_engine
        self.internal_leaderboard = InternalLeaderboardService()

    async def get_smart_money_alerts(self, min_score: float | None = None) -> list[dict[str, Any]]:
        min_confidence = min_score or safe_float(os.getenv("MIN_ALERT_CONFIDENCE_SCORE"), 90.0)
        opportunities = await self.smart_money_engine.get_top_3_daily_opportunities(
            polymarket_client=self.polymarket_client,
            leaderboard_service=self.leaderboard_service,
            wallet_tracker=self.wallet_tracker,
        )
        return [item for item in opportunities if safe_float(item.get("confidence_score")) >= min_confidence]

    async def refresh_winning_traders_watchlist(self) -> list[dict[str, Any]]:
        return await self.internal_leaderboard.get_winning_traders_watchlist()

    async def monitor_winning_trader_activity(self, bot=None) -> list[dict[str, Any]]:
        if os.getenv("TRADER_ALERTS_ENABLED", "true").lower() != "true":
            return []
        watchlist = await self.refresh_winning_traders_watchlist()
        if not watchlist:
            return []
        alerts = await self.detect_new_trader_entries(watchlist)
        if bot:
            for alert in alerts:
                await self.send_winning_trader_alert_async(bot, alert)
        return alerts

    async def detect_new_trader_entries(self, watchlist: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._detect_new_trader_entries_sync, watchlist)

    def _detect_new_trader_entries_sync(self, watchlist: list[dict[str, Any]]) -> list[dict[str, Any]]:
        min_amount = safe_float(os.getenv("TRADER_ALERT_MIN_AMOUNT"), 0.0)
        only_sports = os.getenv("TRADER_ALERT_ONLY_SPORTS", "true").lower() == "true"
        detected: list[dict[str, Any]] = []

        for trader in watchlist[:25]:
            wallet = trader.get("wallet_address")
            if not wallet:
                continue
            try:
                activities = self.wallet_tracker._get_user_activity_sync(wallet, limit=20)
            except Exception:
                logger.exception("No se pudo consultar actividad de wallet", extra={"wallet": wallet})
                continue

            for activity in activities:
                normalized = self._normalize_activity(activity, trader)
                if not normalized:
                    continue
                if only_sports and not normalized.get("sport"):
                    continue
                if safe_float(normalized.get("entry_amount")) < min_amount:
                    continue
                saved = self._save_alert_if_new(normalized)
                if saved:
                    self._save_alert_as_trader_pick(normalized)
                    if self._passes_premium_alert_filter(normalized):
                        detected.append(normalized)
        return detected

    async def send_winning_trader_alert(self, bot, alert: dict[str, Any]) -> int:
        return await self.send_winning_trader_alert_async(bot, alert)

    def _send_winning_trader_alert_sync(self, bot, alert: dict[str, Any]) -> int:
        text = self.format_winning_trader_alert(alert)
        sent = 0
        with SessionLocal() as db:
            subscriptions = (
                db.query(AlertSubscription)
                .filter(AlertSubscription.is_active.is_(True))
                .all()
            )
        for subscription in subscriptions:
            try:
                asyncio.run_coroutine_threadsafe(
                    bot.send_message(chat_id=subscription.telegram_chat_id, text=text),
                    asyncio.get_event_loop(),
                )
                self.mark_alert_as_sent(
                    alert,
                    telegram_chat_id=str(subscription.telegram_chat_id),
                )
                sent += 1
            except RuntimeError:
                logger.warning("No active event loop for Telegram alert send")
            except Exception:
                logger.exception("No se pudo enviar alerta a Telegram")
        return sent

    def mark_alert_as_sent(self, alert: dict[str, Any], telegram_chat_id: str | None = None) -> None:
        activity_id = alert.get("activity_id")
        transaction_hash = alert.get("transaction_hash")
        with SessionLocal() as db:
            query = db.query(TraderAlert)
            if activity_id:
                row = query.filter(TraderAlert.activity_id == activity_id).first()
            elif transaction_hash:
                row = query.filter(TraderAlert.transaction_hash == transaction_hash).first()
            else:
                row = None
            if row:
                row.sent_to_telegram = True
                row.telegram_chat_id = telegram_chat_id
                db.commit()

    async def send_winning_trader_alert_async(self, bot, alert: dict[str, Any]) -> int:
        if not self._can_send_alert_now():
            return 0
        text = self.format_winning_trader_alert(alert)
        sent = 0
        with SessionLocal() as db:
            subscriptions = (
                db.query(AlertSubscription)
                .filter(AlertSubscription.is_active.is_(True))
                .all()
            )
        for subscription in subscriptions:
            try:
                await bot.send_message(chat_id=subscription.telegram_chat_id, text=text)
                self.mark_alert_as_sent(alert, telegram_chat_id=str(subscription.telegram_chat_id))
                sent += 1
            except Exception:
                logger.exception("No se pudo enviar alerta a Telegram")
        return sent

    def _normalize_activity(self, activity: dict[str, Any], trader: dict[str, Any]) -> dict[str, Any] | None:
        wallet = trader.get("wallet_address")
        title = activity.get("title") or activity.get("eventTitle") or activity.get("marketTitle") or ""
        question = activity.get("question") or activity.get("marketQuestion") or title
        slug = activity.get("slug") or activity.get("marketSlug") or activity.get("eventSlug") or ""
        outcome = activity.get("outcome") or activity.get("outcomeName") or activity.get("side")
        if not wallet or not outcome:
            return None

        sport = self._infer_sport(title=title, question=question, slug=slug)
        market_type = MarketInterpreter.detect_market_type(
            {
                "question": question,
                "title": title,
                "slug": slug,
                "outcomes": [outcome],
            },
            sport_key=sport,
        )
        price = safe_float(activity.get("price") or activity.get("avgPrice") or activity.get("pricePaid"))
        size = safe_float(activity.get("size") or activity.get("amount") or activity.get("shares"))
        entry_amount = safe_float(activity.get("usdcSize") or activity.get("value") or activity.get("cashValue"))
        if not entry_amount and price and size:
            entry_amount = price * size

        timestamp = (
            try_parse_datetime(str(activity.get("timestamp") or activity.get("createdAt") or ""))
            or datetime.utcnow()
        )
        market_id = str(activity.get("marketId") or activity.get("market_id") or activity.get("market") or "")
        condition_id = str(activity.get("conditionId") or activity.get("condition_id") or "")
        activity_id = str(activity.get("id") or activity.get("activityId") or "")
        transaction_hash = str(activity.get("transactionHash") or activity.get("txHash") or activity.get("hash") or "")
        if not activity_id:
            activity_id = self._activity_fingerprint(wallet, market_id, condition_id, str(outcome), str(timestamp))

        humanized_pick = MarketInterpreter.humanize_outcome(
            str(outcome),
            str(question or title),
            sport_key=sport,
            market_type=market_type,
        )
        american_odds = probability_to_american_odds(price)
        implied_probability = american_odds_to_implied_probability(american_odds)
        confidence_score = self._activity_confidence_score(activity, trader)
        bankroll_mxn = safe_float(os.getenv("USER_BANKROLL_MXN"), 2000.0)
        suggested_stake_mxn = calculate_suggested_stake(bankroll_mxn, confidence_score)
        liquidity = safe_float(
            activity.get("liquidity")
            or activity.get("liquidityNum")
            or activity.get("marketLiquidity")
        )
        consensus_percentage = safe_float(activity.get("consensusPercentage"), safe_float(trader.get("win_rate")))
        return {
            "wallet_address": wallet,
            "username": trader.get("username"),
            "record": f"{trader.get('wins', 0)}-{trader.get('losses', 0)}",
            "win_rate": trader.get("win_rate", 0.0),
            "roi_estimated": trader.get("roi_estimated", 0.0),
            "sport": sport,
            "market_type": market_type,
            "game_name": title or question or "Mercado deportivo",
            "market_id": market_id,
            "event_id": str(activity.get("eventId") or activity.get("event_id") or ""),
            "condition_id": condition_id,
            "market_question": question,
            "pick_side": str(outcome),
            "pick_label": humanized_pick,
            "humanized_pick": humanized_pick,
            "entry_price": price,
            "entry_amount": entry_amount,
            "entry_timestamp": timestamp,
            "american_odds": american_odds,
            "implied_probability": implied_probability,
            "confidence_score": confidence_score,
            "consensus_percentage": consensus_percentage,
            "liquidity": liquidity,
            "bankroll_mxn": bankroll_mxn,
            "suggested_stake_mxn": suggested_stake_mxn,
            "activity_id": activity_id,
            "transaction_hash": transaction_hash,
            "smart_money_score": trader.get("avg_smart_money_score", 0.0),
            "raw_payload": activity,
        }

    def _save_alert_if_new(self, alert: dict[str, Any]) -> bool:
        with SessionLocal() as db:
            duplicate_filters = [TraderAlert.activity_id == alert.get("activity_id")]
            if alert.get("transaction_hash"):
                duplicate_filters.append(TraderAlert.transaction_hash == alert.get("transaction_hash"))
            duplicate = db.query(TraderAlert).filter(or_(*duplicate_filters)).first()
            if not duplicate and not alert.get("transaction_hash"):
                duplicate = (
                    db.query(TraderAlert)
                    .filter(TraderAlert.wallet_address == alert.get("wallet_address"))
                    .filter(TraderAlert.market_id == alert.get("market_id"))
                    .filter(TraderAlert.condition_id == alert.get("condition_id"))
                    .filter(TraderAlert.pick_side == alert.get("pick_side"))
                    .filter(TraderAlert.activity_id == alert.get("activity_id"))
                    .first()
                )
            if duplicate:
                return False

            db.add(
                TraderAlert(
                    wallet_address=alert.get("wallet_address") or "",
                    username=alert.get("username"),
                    sport=alert.get("sport"),
                    market_type=alert.get("market_type") or UNKNOWN,
                    game_name=alert.get("game_name"),
                    market_id=alert.get("market_id"),
                    event_id=alert.get("event_id"),
                    condition_id=alert.get("condition_id"),
                    pick_side=alert.get("pick_side"),
                    pick_label=alert.get("pick_label"),
                    humanized_pick=alert.get("humanized_pick"),
                    entry_price=alert.get("entry_price"),
                    entry_amount=safe_float(alert.get("entry_amount")),
                    activity_id=alert.get("activity_id"),
                    transaction_hash=alert.get("transaction_hash"),
                    sent_to_telegram=False,
                    raw_payload=alert.get("raw_payload"),
                )
            )
            db.commit()
            return True

    def _save_alert_as_trader_pick(self, alert: dict[str, Any]) -> None:
        try:
            self.internal_leaderboard._save_trader_pick_sync(
                {
                    "wallet_address": alert.get("wallet_address"),
                    "username": alert.get("username"),
                    "sport": alert.get("sport"),
                    "league": alert.get("sport"),
                    "market_type": alert.get("market_type"),
                    "game_name": alert.get("game_name"),
                    "market_id": alert.get("market_id"),
                    "event_id": alert.get("event_id"),
                    "condition_id": alert.get("condition_id"),
                    "market_question": alert.get("market_question"),
                    "pick_side": alert.get("pick_side"),
                    "pick_label": alert.get("pick_label"),
                    "humanized_pick": alert.get("humanized_pick"),
                    "entry_price": alert.get("entry_price"),
                    "entry_amount": alert.get("entry_amount"),
                    "entry_timestamp": alert.get("entry_timestamp"),
                    "source": "WINNING_TRADER_ALERT",
                    "source_signal_id": alert.get("activity_id"),
                    "smart_money_score": alert.get("smart_money_score"),
                    "consensus_percentage": alert.get("consensus_percentage"),
                    "raw_payload": alert.get("raw_payload"),
                }
            )
        except Exception:
            logger.exception("No se pudo guardar alerta como TraderPick")

    def _infer_sport(self, title: str, question: str, slug: str) -> str | None:
        normalized = {
            "title": title,
            "question": question,
            "event_slug": slug,
            "market_slug": slug,
        }
        for sport_key in ["lmb", "mlb", "nba", "nfl", "tennis", "fifa_world_cup", "soccer"]:
            config = SPORT_QUERY_CONFIG.get(sport_key) or {}
            try:
                if PolymarketClient._matches_sport_terms(normalized, config, sport_key):
                    return sport_key
            except Exception:
                continue
        return None

    @staticmethod
    def format_alerts(alerts: list[dict[str, Any]]) -> str:
        if not alerts:
            return (
                "🚨 ALERTAS SMART MONEY\n\n"
                "No hay alertas fuertes activas en este momento.\n\n"
                "Estoy revisando NBA, NFL, MLB, MLB Over/Under, LMB, LMB Over/Under, "
                "Soccer, FIFA World Cup y Tennis."
            )

        lines = ["🚨 SMART MONEY ALERT"]
        for alert in alerts[:5]:
            lines.extend(
                [
                    "",
                    "Deporte:",
                    str(alert.get("sport_label") or alert.get("sport") or "N/D"),
                    "",
                    "Juego:",
                    str(alert.get("game_name") or "N/D"),
                    "",
                    "Mercado:",
                    str(alert.get("pick_label") or "N/D"),
                    "",
                    "Wallet top:",
                    str(alert.get("top_wallet_name") or "N/D"),
                    "",
                    "Posición:",
                    str(alert.get("pick_label") or "N/D"),
                    "",
                    "Score:",
                    f"{alert.get('smart_money_score', 0):.1f}/10",
                ]
            )
        lines.extend(["", "⚠️ Información estadística. No garantiza resultados."])
        return "\n".join(lines)

    @staticmethod
    def format_winning_trader_alert(alert: dict[str, Any]) -> str:
        sport_label = {
            "mlb": "MLB",
            "lmb": "LMB",
            "nba": "NBA",
            "nfl": "NFL",
            "soccer": "Soccer",
            "fifa_world_cup": "FIFA World Cup",
            "tennis": "Tennis",
        }.get(alert.get("sport"), alert.get("sport") or "N/D")
        market_label = "Over / Under carreras" if alert.get("market_type") == "OVER_UNDER" else alert.get("market_type")
        timestamp = alert.get("entry_timestamp")
        hour = timestamp.strftime("%I:%M %p") if isinstance(timestamp, datetime) else "N/D"
        return "\n".join(
            [
                "🚨 TRADER GANADOR ENTRÓ",
                "",
                "Trader:",
                alert.get("username") or short_wallet(alert.get("wallet_address")),
                "",
                "Récord en mi bot:",
                str(alert.get("record") or "N/D"),
                "",
                "Win Rate:",
                f"{safe_float(alert.get('win_rate')):.1f}%",
                "",
                "Deporte:",
                sport_label,
                "",
                "Juego:",
                str(alert.get("game_name") or "N/D"),
                "",
                "Mercado:",
                str(market_label or "N/D"),
                "",
                "Apuesta detectada:",
                str(alert.get("humanized_pick") or alert.get("pick_label") or "N/D"),
                "",
                "Precio:",
                f"{safe_float(alert.get('entry_price')):.2f}" if alert.get("entry_price") else "N/D",
                "",
                "Monto estimado:",
                f"${safe_float(alert.get('entry_amount')):,.2f}",
                "",
                "Hora:",
                hour,
                "",
                "Score:",
                f"{safe_float(alert.get('smart_money_score')):.1f}/10",
                "",
                "⚠️ Información estadística. No garantiza resultados.",
            ]
        )

    @staticmethod
    def format_alerts(alerts: list[dict[str, Any]]) -> str:
        if not alerts:
            return (
                "🚨 ALERTAS PREMIUM SMART MONEY\n\n"
                "No hay alertas premium activas en este momento.\n\n"
                "Filtro actual: Smart Money Confidence >= 90/100."
            )

        lines = ["🚨 ALERTAS PREMIUM SMART MONEY"]
        for alert in alerts[:5]:
            lines.extend(
                [
                    "",
                    "Deporte:",
                    str(alert.get("sport_label") or alert.get("sport") or "N/D"),
                    "",
                    "Juego:",
                    str(alert.get("game_name") or "N/D"),
                    "",
                    "Pick:",
                    str(alert.get("pick_label") or "N/D"),
                    "",
                    "Momio estimado:",
                    format_american_odds(alert.get("american_odds")),
                    "",
                    "Smart Money Confidence:",
                    f"{safe_float(alert.get('confidence_score')):.0f}/100",
                    "",
                    "Monto sugerido:",
                    format_mxn_amount(alert.get("suggested_stake_mxn")),
                ]
            )
        lines.extend(["", "⚠️ Información estadística. No garantiza resultados."])
        return "\n".join(lines)

    @staticmethod
    def format_winning_trader_alert(alert: dict[str, Any]) -> str:
        sport_label = {
            "mlb": "MLB",
            "lmb": "LMB",
            "nba": "NBA",
            "nfl": "NFL",
            "soccer": "Soccer",
            "fifa_world_cup": "FIFA World Cup",
            "tennis": "Tennis",
        }.get(alert.get("sport"), alert.get("sport") or "N/D")
        market_label = "Over / Under carreras" if alert.get("market_type") == "OVER_UNDER" else alert.get("market_type")
        timestamp = alert.get("entry_timestamp")
        hour = timestamp.strftime("%I:%M %p") if isinstance(timestamp, datetime) else "N/D"
        return "\n".join(
            [
                "🚨 ALERTA PREMIUM SMART MONEY",
                "",
                "Trader ganador detectado:",
                alert.get("username") or short_wallet(alert.get("wallet_address")),
                "",
                "Récord interno:",
                str(alert.get("record") or "N/D"),
                "",
                "Deporte:",
                sport_label,
                "",
                "Juego:",
                str(alert.get("game_name") or "N/D"),
                "",
                "Pick:",
                str(alert.get("humanized_pick") or alert.get("pick_label") or "N/D"),
                "",
                "Momio estimado:",
                format_american_odds(alert.get("american_odds")),
                "",
                "Smart Money Confidence:",
                f"{safe_float(alert.get('confidence_score')):.0f}/100",
                "",
                "Monto sugerido:",
                format_mxn_amount(alert.get("suggested_stake_mxn")),
                "",
                "Bankroll:",
                format_mxn_amount(alert.get("bankroll_mxn")),
                "",
                "Hora:",
                hour,
                "",
                "⚠️ No garantiza resultados. Apuesta con responsabilidad.",
            ]
        )

    @staticmethod
    def _activity_confidence_score(activity: dict[str, Any], trader: dict[str, Any]) -> float:
        raw_score = safe_float(trader.get("avg_smart_money_score")) * 10
        win_rate = safe_float(trader.get("win_rate"))
        roi = safe_float(trader.get("roi_estimated"))
        closed = safe_float(trader.get("wins")) + safe_float(trader.get("losses"))
        sample_bonus = min(closed / 20, 1.0) * 10
        roi_bonus = 5 if roi > 0 else 0
        activity_bonus = 5 if safe_float(activity.get("size") or activity.get("amount") or activity.get("shares")) > 0 else 0
        confidence = max(raw_score, win_rate) + sample_bonus + roi_bonus + activity_bonus
        return min(max(confidence, 0), 100)

    @staticmethod
    def _passes_premium_alert_filter(alert: dict[str, Any]) -> bool:
        min_confidence = safe_float(os.getenv("MIN_ALERT_CONFIDENCE_SCORE"), 90.0)
        min_consensus = safe_float(os.getenv("MIN_ALERT_CONSENSUS_PERCENTAGE"), 70.0)
        min_liquidity = safe_float(os.getenv("MIN_ALERT_MARKET_LIQUIDITY"), 0.0)
        return (
            safe_float(alert.get("confidence_score")) >= min_confidence
            and alert.get("sport") in SUPPORTED_ALERT_SPORTS
            and safe_float(alert.get("liquidity")) >= min_liquidity
            and safe_float(alert.get("consensus_percentage")) >= min_consensus
            and safe_float(alert.get("win_rate")) >= safe_float(os.getenv("WINNING_TRADER_MIN_WIN_RATE"), 65.0)
            and safe_float(alert.get("roi_estimated")) > 0
        )

    @staticmethod
    def _can_send_alert_now() -> bool:
        max_alerts = int(safe_float(os.getenv("MAX_ALERTS_PER_DAY"), 5))
        cooldown_minutes = int(safe_float(os.getenv("ALERT_COOLDOWN_MINUTES"), 30))
        now = datetime.utcnow()
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        cooldown_start = now - timedelta(minutes=cooldown_minutes)
        with SessionLocal() as db:
            sent_today = (
                db.query(TraderAlert)
                .filter(TraderAlert.sent_to_telegram.is_(True))
                .filter(TraderAlert.created_at >= day_start)
                .count()
            )
            if sent_today >= max_alerts:
                return False
            recent_sent = (
                db.query(TraderAlert)
                .filter(TraderAlert.sent_to_telegram.is_(True))
                .filter(TraderAlert.created_at >= cooldown_start)
                .first()
            )
            return recent_sent is None

    @staticmethod
    def _activity_fingerprint(wallet: str, market_id: str, condition_id: str, outcome: str, timestamp: str) -> str:
        raw = "|".join([wallet, market_id, condition_id, outcome, timestamp])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]
