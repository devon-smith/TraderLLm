"""OANDA FX trading API client.

Provides real FX market data and order execution through OANDA's v20 API.
"""

import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
import aiohttp
from pydantic import BaseModel

from src.config import get_config
from src.orders.models import CurrencyPair, OrderSide


class OANDAQuote(BaseModel):
    """Two-way FX quote from OANDA."""

    instrument: str
    bid: float
    ask: float
    spread_pips: float
    timestamp: datetime
    quote_id: str
    valid_until: datetime


class OANDAOrder(BaseModel):
    """Executed FX order."""

    order_id: str
    instrument: str
    units: float  # Positive = buy, negative = sell
    price: float
    status: str
    filled_time: Optional[datetime]
    trade_id: Optional[str]


class OANDAClient:
    """
    OANDA v20 REST API client for FX trading.

    Features:
    - Real-time FX quotes
    - Market and limit order execution
    - Position management
    - Practice and live accounts
    """

    def __init__(self):
        self.config = get_config().oanda
        self.base_url = self.config.base_url
        self.headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

    # ========================================================================
    # Currency Pair Mapping
    # ========================================================================

    def _to_oanda_instrument(self, pair: CurrencyPair) -> str:
        """Convert our CurrencyPair enum to OANDA instrument format.

        Args:
            pair: Our CurrencyPair enum (e.g., EURUSD)

        Returns:
            OANDA instrument string (e.g., EUR_USD)
        """
        mapping = {
            CurrencyPair.EURUSD: "EUR_USD",
            CurrencyPair.GBPUSD: "GBP_USD",
            CurrencyPair.USDJPY: "USD_JPY",
            CurrencyPair.AUDUSD: "AUD_USD",
            CurrencyPair.NZDUSD: "NZD_USD",
            CurrencyPair.USDCAD: "USD_CAD",
            CurrencyPair.USDCHF: "USD_CHF",
            CurrencyPair.EURGBP: "EUR_GBP",
            CurrencyPair.GBPJPY: "GBP_JPY",
        }
        return mapping.get(pair, "EUR_USD")

    def _from_oanda_instrument(self, instrument: str) -> CurrencyPair:
        """Convert OANDA instrument to our CurrencyPair enum."""
        mapping = {
            "EUR_USD": CurrencyPair.EURUSD,
            "GBP_USD": CurrencyPair.GBPUSD,
            "USD_JPY": CurrencyPair.USDJPY,
            "AUD_USD": CurrencyPair.AUDUSD,
            "NZD_USD": CurrencyPair.NZDUSD,
            "USD_CAD": CurrencyPair.USDCAD,
            "USD_CHF": CurrencyPair.USDCHF,
            "EUR_GBP": CurrencyPair.EURGBP,
            "GBP_JPY": CurrencyPair.GBPJPY,
        }
        return mapping.get(instrument, CurrencyPair.EURUSD)

    # ========================================================================
    # Market Data
    # ========================================================================

    async def get_quote(
        self, pair: CurrencyPair, amount: Optional[float] = None
    ) -> OANDAQuote:
        """Get real-time two-way quote from OANDA.

        Args:
            pair: Currency pair to quote
            amount: Notional amount (not used by OANDA pricing, but tracked)

        Returns:
            OANDAQuote with bid/ask prices
        """
        instrument = self._to_oanda_instrument(pair)
        url = f"{self.base_url}/v3/accounts/{self.config.account_id}/pricing"

        params = {"instruments": instrument}

        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=self.headers, params=params) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    raise Exception(f"OANDA API error: {resp.status} - {error_text}")

                data = await resp.json()

                if not data.get("prices"):
                    raise Exception(f"No pricing data for {instrument}")

                price_data = data["prices"][0]

                bid = float(price_data["bids"][0]["price"])
                ask = float(price_data["asks"][0]["price"])

                # Calculate spread in pips
                if "JPY" in instrument:
                    spread_pips = round((ask - bid) * 100, 2)
                else:
                    spread_pips = round((ask - bid) * 10000, 2)

                timestamp = datetime.fromisoformat(
                    price_data["time"].replace("Z", "+00:00")
                )

                # OANDA prices are valid for a few seconds
                quote_validity = get_config().trading.quote_validity_seconds
                valid_until = datetime.now(timezone.utc).replace(
                    microsecond=0
                ) + timedelta(seconds=quote_validity)

                return OANDAQuote(
                    instrument=instrument,
                    bid=bid,
                    ask=ask,
                    spread_pips=spread_pips,
                    timestamp=timestamp,
                    quote_id=f"oanda_{instrument}_{int(timestamp.timestamp())}",
                    valid_until=valid_until,
                )

    async def get_account_summary(self) -> Dict[str, Any]:
        """Get account information (balance, margin, etc.)."""
        url = f"{self.base_url}/v3/accounts/{self.config.account_id}/summary"

        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=self.headers) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    raise Exception(f"OANDA API error: {resp.status} - {error_text}")

                data = await resp.json()
                account = data.get("account", {})

                return {
                    "balance": float(account.get("balance", 0)),
                    "currency": account.get("currency", "USD"),
                    "margin_available": float(account.get("marginAvailable", 0)),
                    "open_trade_count": int(account.get("openTradeCount", 0)),
                    "pl": float(account.get("pl", 0)),
                    "unrealized_pl": float(account.get("unrealizedPL", 0)),
                }

    # ========================================================================
    # Order Execution
    # ========================================================================

    async def execute_market_order(
        self,
        pair: CurrencyPair,
        side: OrderSide,
        amount: float,
        client_order_id: Optional[str] = None,
    ) -> OANDAOrder:
        """Execute a market order on OANDA.

        Args:
            pair: Currency pair to trade
            side: BUY or SELL
            amount: Notional amount in base currency
            client_order_id: Optional client ID for tracking

        Returns:
            OANDAOrder with execution details
        """
        instrument = self._to_oanda_instrument(pair)

        # OANDA uses units (positive = buy, negative = sell)
        # Amount is in base currency, convert to units
        units = int(amount)
        if side == OrderSide.SELL:
            units = -units

        url = f"{self.base_url}/v3/accounts/{self.config.account_id}/orders"

        order_payload = {
            "order": {
                "type": "MARKET",
                "instrument": instrument,
                "units": str(units),
                "timeInForce": "FOK",  # Fill or Kill
                "positionFill": "DEFAULT",
            }
        }

        if client_order_id:
            order_payload["order"]["clientExtensions"] = {
                "id": client_order_id,
                "tag": "traderllm",
            }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                url, headers=self.headers, json=order_payload
            ) as resp:
                if resp.status not in (200, 201):
                    error_text = await resp.text()
                    raise Exception(
                        f"OANDA order execution failed: {resp.status} - {error_text}"
                    )

                data = await resp.json()

                # Extract fill details
                fill = data.get("orderFillTransaction", {})

                if not fill:
                    raise Exception("Order not filled")

                return OANDAOrder(
                    order_id=fill.get("id", ""),
                    instrument=instrument,
                    units=float(fill.get("units", 0)),
                    price=float(fill.get("price", 0)),
                    status="FILLED",
                    filled_time=datetime.fromisoformat(
                        fill.get("time", "").replace("Z", "+00:00")
                    ),
                    trade_id=fill.get("tradeOpened", {}).get("tradeID"),
                )

    async def execute_limit_order(
        self,
        pair: CurrencyPair,
        side: OrderSide,
        amount: float,
        price: float,
        client_order_id: Optional[str] = None,
    ) -> OANDAOrder:
        """Execute a limit order on OANDA.

        Args:
            pair: Currency pair to trade
            side: BUY or SELL
            amount: Notional amount in base currency
            price: Limit price
            client_order_id: Optional client ID for tracking

        Returns:
            OANDAOrder with order details (may not be filled yet)
        """
        instrument = self._to_oanda_instrument(pair)

        # OANDA uses units (positive = buy, negative = sell)
        units = int(amount)
        if side == OrderSide.SELL:
            units = -units

        url = f"{self.base_url}/v3/accounts/{self.config.account_id}/orders"

        order_payload = {
            "order": {
                "type": "LIMIT",
                "instrument": instrument,
                "units": str(units),
                "price": str(price),
                "timeInForce": "GTC",  # Good Till Cancelled
                "positionFill": "DEFAULT",
            }
        }

        if client_order_id:
            order_payload["order"]["clientExtensions"] = {
                "id": client_order_id,
                "tag": "traderllm",
            }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                url, headers=self.headers, json=order_payload
            ) as resp:
                if resp.status not in (200, 201):
                    error_text = await resp.text()
                    raise Exception(
                        f"OANDA order placement failed: {resp.status} - {error_text}"
                    )

                data = await resp.json()

                # Extract order details
                order = data.get("orderCreateTransaction", {})

                return OANDAOrder(
                    order_id=order.get("id", ""),
                    instrument=instrument,
                    units=float(order.get("units", 0)),
                    price=float(order.get("price", 0)),
                    status="PENDING",
                    filled_time=None,
                    trade_id=None,
                )

    async def get_open_positions(self) -> list[Dict[str, Any]]:
        """Get all open positions."""
        url = f"{self.base_url}/v3/accounts/{self.config.account_id}/openPositions"

        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=self.headers) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    raise Exception(f"OANDA API error: {resp.status} - {error_text}")

                data = await resp.json()

                positions = []
                for pos in data.get("positions", []):
                    positions.append({
                        "instrument": pos.get("instrument"),
                        "units": float(pos.get("long", {}).get("units", 0))
                        + float(pos.get("short", {}).get("units", 0)),
                        "unrealized_pl": float(pos.get("unrealizedPL", 0)),
                    })

                return positions

    async def close_position(self, pair: CurrencyPair) -> Dict[str, Any]:
        """Close all positions in a currency pair."""
        instrument = self._to_oanda_instrument(pair)
        url = f"{self.base_url}/v3/accounts/{self.config.account_id}/positions/{instrument}/close"

        payload = {
            "longUnits": "ALL",
            "shortUnits": "ALL",
        }

        async with aiohttp.ClientSession() as session:
            async with session.put(url, headers=self.headers, json=payload) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    raise Exception(f"OANDA close failed: {resp.status} - {error_text}")

                return await resp.json()


# Factory function
def create_oanda_client() -> OANDAClient:
    """Create OANDA client with current configuration."""
    return OANDAClient()
