import asyncio
import logging
import os
from typing import Any

import requests

from utils.helpers import safe_float

logger = logging.getLogger(__name__)


class WalletTracker:
    """Matches leaderboard wallets against public market position data."""

    def __init__(self, data_api_url: str | None = None, timeout: int | None = None) -> None:
        self.data_api_url = (
            data_api_url or os.getenv("POLYMARKET_DATA_API_URL") or "https://data-api.polymarket.com"
        ).rstrip("/")
        self.timeout = timeout or int(os.getenv("REQUEST_TIMEOUT_SECONDS", "15"))
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "polymarket-sports-smart-money-bot/0.1"})

    async def detect_top_trader_positions(
        self,
        condition_id: str,
        top_traders: list[dict[str, Any]],
        fallback_wallet_scan: bool = True,
    ) -> list[dict[str, Any]]:
        market_positions = await self.get_market_positions(condition_id)
        matched = self._match_positions_to_traders(market_positions, top_traders)

        if matched or not fallback_wallet_scan:
            return matched

        # Fallback: ask for each leaderboard wallet directly. This is slower but more precise
        # when /v1/market-positions returns only larger public holders.
        logger.info("No market-position matches; checking top wallets individually")
        return await self._fetch_wallet_positions(condition_id, top_traders)

    async def get_market_positions(self, condition_id: str) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._get_market_positions_sync, condition_id)

    async def get_user_activity(self, wallet_address: str, limit: int = 25) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._get_user_activity_sync, wallet_address, limit)

    def _get_user_activity_sync(self, wallet_address: str, limit: int = 25) -> list[dict[str, Any]]:
        payload = self._get(
            "/activity",
            params={
                "user": wallet_address,
                "limit": limit,
                "type": "TRADE",
            },
        )
        return payload if isinstance(payload, list) else []

    def _get_market_positions_sync(self, condition_id: str) -> list[dict[str, Any]]:
        payload = self._get(
            "/v1/market-positions",
            params={
                "market": condition_id,
                "status": "OPEN",
                "sortBy": "TOKENS",
                "sortDirection": "DESC",
                "limit": 500,
            },
        )
        flattened: list[dict[str, Any]] = []
        if not isinstance(payload, list):
            return flattened

        for outcome_group in payload:
            for position in outcome_group.get("positions") or []:
                if safe_float(position.get("size")) > 0:
                    flattened.append(position)
        return flattened

    async def _fetch_wallet_positions(
        self,
        condition_id: str,
        top_traders: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        semaphore = asyncio.Semaphore(8)

        async def fetch(trader: dict[str, Any]) -> list[dict[str, Any]]:
            async with semaphore:
                return await asyncio.to_thread(
                    self._get_wallet_position_sync,
                    trader,
                    condition_id,
                )

        results = await asyncio.gather(*(fetch(trader) for trader in top_traders))
        return [position for group in results for position in group]

    def _get_wallet_position_sync(
        self,
        trader: dict[str, Any],
        condition_id: str,
    ) -> list[dict[str, Any]]:
        wallet = trader.get("proxyWallet")
        if not wallet:
            return []

        payload = self._get(
            "/positions",
            params={
                "user": wallet,
                "market": condition_id,
                "sizeThreshold": 0,
                "limit": 50,
                "sortBy": "TOKENS",
                "sortDirection": "DESC",
            },
        )
        if not isinstance(payload, list):
            return []

        matched = []
        for position in payload:
            if str(position.get("conditionId", "")).lower() != condition_id.lower():
                continue
            if safe_float(position.get("size")) <= 0:
                continue
            matched.append(self._enrich_position(position, trader))
        return matched

    def _match_positions_to_traders(
        self,
        positions: list[dict[str, Any]],
        top_traders: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        traders_by_wallet = {
            trader["proxyWallet"].lower(): trader
            for trader in top_traders
            if trader.get("proxyWallet")
        }
        matched = []
        for position in positions:
            wallet = str(position.get("proxyWallet", "")).lower()
            trader = traders_by_wallet.get(wallet)
            if not trader:
                continue
            matched.append(self._enrich_position(position, trader))
        return matched

    @staticmethod
    def _enrich_position(position: dict[str, Any], trader: dict[str, Any]) -> dict[str, Any]:
        enriched = dict(position)
        enriched.update(
            {
                "rank": trader.get("rank"),
                "userName": trader.get("userName") or position.get("name"),
                "leaderboardPnl": safe_float(trader.get("pnl")),
                "leaderboardVolume": safe_float(trader.get("vol")),
                "estimatedRoi": safe_float(trader.get("estimatedRoi")),
                "verifiedBadge": bool(trader.get("verifiedBadge")),
            }
        )
        return enriched

    def _get(self, path: str, params: dict[str, Any]) -> Any:
        url = f"{self.data_api_url}{path}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            logger.warning("Data API wallet request failed: %s", exc)
            return None
        except ValueError:
            logger.warning("Data API wallet request returned non-JSON response")
            return None
