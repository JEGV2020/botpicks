import logging
import os
from collections.abc import Generator
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
REDIS_URL = os.getenv("REDIS_URL")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQLITE_FALLBACK_URL = f"sqlite:///{PROJECT_ROOT / 'polymarket_bot.db'}"

database_url = DATABASE_URL or SQLITE_FALLBACK_URL
connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}

engine = create_engine(database_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from db.models import Base

    Base.metadata.create_all(bind=engine)
    if database_url.startswith("sqlite"):
        _ensure_sqlite_schema()
    if not DATABASE_URL:
        logger.info("DATABASE_URL not configured; using local SQLite fallback")


def _ensure_sqlite_schema() -> None:
    required_columns = {
        "predictions": {
            "market_type": "VARCHAR(32) DEFAULT 'UNKNOWN'",
            "total_line": "FLOAT",
            "pick_direction": "VARCHAR(16)",
        },
        "prediction_traders": {
            "market_type": "VARCHAR(32) DEFAULT 'UNKNOWN'",
        },
    }
    with engine.begin() as conn:
        for table, columns in required_columns.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            }
            for column_name, column_type in columns.items():
                if column_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column_name} {column_type}"))


def get_redis_client():
    if not REDIS_URL:
        logger.info("REDIS_URL not configured; Redis is disabled")
        return None

    import redis

    return redis.from_url(REDIS_URL, decode_responses=True)
