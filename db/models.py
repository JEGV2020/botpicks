from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TrackedWallet(Base):
    __tablename__ = "tracked_wallets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    proxy_wallet: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    leaderboard_rank: Mapped[str | None] = mapped_column(String(32), nullable=True)
    estimated_roi: Mapped[float] = mapped_column(Float, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MarketSnapshot(Base):
    __tablename__ = "market_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    condition_id: Mapped[str] = mapped_column(String(128), index=True)
    event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(Text)
    sport_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    volume: Mapped[float] = mapped_column(Float, default=0.0)
    liquidity: Mapped[float] = mapped_column(Float, default=0.0)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SmartMoneyReport(Base):
    __tablename__ = "smart_money_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    condition_id: Mapped[str] = mapped_column(String(128), index=True)
    consensus_side: Mapped[str] = mapped_column(String(255))
    bullish_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    bearish_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    smart_money_score: Mapped[float] = mapped_column(Float, default=0.0)
    weighted_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AlertSubscription(Base):
    __tablename__ = "alert_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    telegram_chat_id: Mapped[str] = mapped_column(String(64), index=True)
    sport_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    min_score: Mapped[float] = mapped_column(Float, default=7.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    sport: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    game_name: Mapped[str] = mapped_column(Text)
    market_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pick_side: Mapped[str] = mapped_column(String(255))
    pick_label: Mapped[str] = mapped_column(Text)
    dominant_outcome: Mapped[str] = mapped_column(String(255))
    market_type: Mapped[str] = mapped_column(String(32), default="UNKNOWN", index=True)
    total_line: Mapped[float | None] = mapped_column(Float, nullable=True)
    pick_direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    consensus_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    smart_money_score: Mapped[float] = mapped_column(Float, default=0.0)
    top_wallets_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    final_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    profit_loss_estimated: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PredictionTrader(Base):
    __tablename__ = "prediction_traders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    sport: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    game_name: Mapped[str] = mapped_column(Text)
    trader_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    wallet: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    pick_side: Mapped[str] = mapped_column(String(255))
    pick_label: Mapped[str] = mapped_column(Text)
    market_type: Mapped[str] = mapped_column(String(32), default="UNKNOWN", index=True)
    avg_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    size: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_roi: Mapped[float] = mapped_column(Float, default=0.0)


class WalletSportStats(Base):
    __tablename__ = "wallet_sport_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    wallet_address: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sport: Mapped[str] = mapped_column(String(32), index=True)
    market_type: Mapped[str] = mapped_column(String(32), default="UNKNOWN", index=True)
    total_picks: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    losses: Mapped[int] = mapped_column(Integer, default=0)
    voids: Mapped[int] = mapped_column(Integer, default=0)
    win_rate: Mapped[float] = mapped_column(Float, default=0.0)
    roi_estimated: Mapped[float] = mapped_column(Float, default=0.0)
    avg_smart_money_score: Mapped[float] = mapped_column(Float, default=0.0)
    last_pick_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TraderPick(Base):
    __tablename__ = "trader_picks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    wallet_address: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sport: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    league: Mapped[str | None] = mapped_column(String(64), nullable=True)
    market_type: Mapped[str] = mapped_column(String(32), default="UNKNOWN", index=True)
    game_name: Mapped[str] = mapped_column(Text)
    market_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    condition_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    market_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    pick_side: Mapped[str] = mapped_column(String(255), index=True)
    pick_label: Mapped[str] = mapped_column(Text)
    humanized_pick: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    entry_amount: Mapped[float] = mapped_column(Float, default=0.0)
    entry_timestamp: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_signal_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
    final_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    won: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    smart_money_score: Mapped[float] = mapped_column(Float, default=0.0)
    consensus_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    raw_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class InternalTraderLeaderboard(Base):
    __tablename__ = "internal_trader_leaderboard"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    wallet_address: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sport: Mapped[str] = mapped_column(String(32), default="ALL", index=True)
    market_type: Mapped[str] = mapped_column(String(32), default="ALL", index=True)
    total_picks: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    losses: Mapped[int] = mapped_column(Integer, default=0)
    voids: Mapped[int] = mapped_column(Integer, default=0)
    win_rate: Mapped[float] = mapped_column(Float, default=0.0)
    roi_estimated: Mapped[float] = mapped_column(Float, default=0.0)
    avg_entry_price: Mapped[float] = mapped_column(Float, default=0.0)
    avg_smart_money_score: Mapped[float] = mapped_column(Float, default=0.0)
    avg_consensus_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    current_streak: Mapped[int] = mapped_column(Integer, default=0)
    best_streak: Mapped[int] = mapped_column(Integer, default=0)
    worst_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_pick_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_win_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_loss_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TraderAlert(Base):
    __tablename__ = "trader_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    wallet_address: Mapped[str] = mapped_column(String(64), index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sport: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    market_type: Mapped[str] = mapped_column(String(32), default="UNKNOWN", index=True)
    game_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    market_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    event_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    condition_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    pick_side: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pick_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    humanized_pick: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    entry_amount: Mapped[float] = mapped_column(Float, default=0.0)
    activity_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    transaction_hash: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    sent_to_telegram: Mapped[bool] = mapped_column(Boolean, default=False)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    raw_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
