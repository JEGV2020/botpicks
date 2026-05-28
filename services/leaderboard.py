import asyncio
import logging
import os
from typing import Any

import requests

from utils.helpers import safe_float

logger = logging.getLogger(__name__)


class LeaderboardService:
    """Reads the public Polymarket sports leaderboard."""

    def __init__(self, data_api_url: str | None = None, timeout: int | None = None) -> None:
        self.data_api_url = (
            data_api_url or os.getenv("POLYMARKET_DATA_API_URL") or "https://data-api.polymarket.com"
        ).rstrip("/")
        self.timeout = timeout or int(os.getenv("REQUEST_TIMEOUT_SECONDS", "15"))
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "polymarket-sports-smart-money-bot/0.1"})

    async def get_top_traders(
        self,
        category: str = "SPORTS",
        time_period: str = "MONTH",
        order_by: str = "PNL",
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        return await asyncio.to_thread(
            self._get_top_traders_sync,
            category,
            time_period,
            order_by,
            limit,
        )

    def _get_top_traders_sync(
        self,
        category: str,
        time_period: str,
        order_by: str,
        limit: int,
    ) -> list[dict[str, Any]]:
        params = {
            "category": category,
            "timePeriod": time_period,
            "orderBy": order_by,
            "limit": min(max(limit, 1), 50),
        }
        payload = self._get("/v1/leaderboard", params=params)
        traders = self._normalize_traders(payload)

        if not traders and time_period != "ALL":
            logger.info("Leaderboard empty for %s; retrying ALL period", time_period)
            params["timePeriod"] = "ALL"
            traders = self._normalize_traders(self._get("/v1/leaderboard", params=params))

        return traders

    def _get(self, path: str, params: dict[str, Any]) -> Any:
        url = f"{self.data_api_url}{path}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            logger.warning("Data API leaderboard request failed: %s", exc)
            return None
        except ValueError:
            logger.warning("Data API leaderboard returned non-JSON response")
            return None

    @staticmethod
    def _normalize_traders(payload: Any) -> list[dict[str, Any]]:
        if not isinstance(payload, list):
            return []

        traders = []
        for item in payload:
            wallet = item.get("proxyWallet")
            if not wallet:
                continue
            volume = safe_float(item.get("vol"))
            pnl = safe_float(item.get("pnl"))
            estimated_roi = (pnl / volume * 100) if volume else 0.0
            traders.append(
                {
                    "rank": item.get("rank"),
                    "proxyWallet": wallet.lower(),
                    "userName": item.get("userName") or wallet[:10],
                    "vol": volume,
                    "pnl": pnl,
                    "estimatedRoi": estimated_roi,
                    "profileImage": item.get("profileImage"),
                    "xUsername": item.get("xUsername"),
                    "verifiedBadge": bool(item.get("verifiedBadge")),
                }
            )
        return traders

