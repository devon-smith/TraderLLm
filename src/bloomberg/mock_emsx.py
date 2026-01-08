"""Mock Bloomberg EMSX client for development and testing."""

import asyncio
import random
from datetime import datetime
from typing import Awaitable, Callable, Optional
from uuid import uuid4

from src.bloomberg.interfaces import EMSXClientInterface, EMSXFill, EMSXOrder


class MockEMSXClient(EMSXClientInterface):
    """Mock implementation of Bloomberg EMSX client.

    Simulates order creation, routing, and execution for development.
    """

    def __init__(
        self,
        fill_delay_seconds: float = 0.5,
        fill_probability: float = 0.95,
    ):
        """Initialize mock EMSX client.

        Args:
            fill_delay_seconds: Simulated delay before fills
            fill_probability: Probability of order getting filled
        """
        self._connected = False
        self._fill_delay = fill_delay_seconds
        self._fill_prob = fill_probability

        # Order storage
        self._orders: dict[int, EMSXOrder] = {}
        self._sequence_counter = 1000

        # Callbacks
        self._on_update: Optional[Callable[[EMSXOrder], Awaitable[None]]] = None
        self._on_fill: Optional[Callable[[EMSXFill], Awaitable[None]]] = None

        # Execution log
        self._execution_log: list[dict] = []

    async def connect(self) -> None:
        """Simulate connection to EMSX."""
        await asyncio.sleep(0.1)
        self._connected = True

    async def disconnect(self) -> None:
        """Simulate disconnection."""
        self._connected = False

    async def create_order(self, order: EMSXOrder) -> int:
        """Create a new order in mock EMSX.

        Args:
            order: Order details

        Returns:
            EMSX sequence number
        """
        if not self._connected:
            raise RuntimeError("Not connected to EMSX")

        # Assign sequence number
        seq = self._sequence_counter
        self._sequence_counter += 1

        order.emsx_sequence = seq
        order.status = "NEW"
        self._orders[seq] = order

        # Log the order
        self._execution_log.append({
            "type": "order_created",
            "sequence": seq,
            "ticker": order.ticker,
            "side": order.side,
            "amount": order.amount,
            "timestamp": datetime.now().isoformat(),
        })

        # Notify if subscribed
        if self._on_update:
            await self._on_update(order)

        return seq

    async def route_order(
        self,
        emsx_sequence: int,
        broker: str,
        strategy: Optional[str] = None,
    ) -> int:
        """Route an order to a broker.

        This triggers the simulated execution flow.
        """
        if not self._connected:
            raise RuntimeError("Not connected to EMSX")

        order = self._orders.get(emsx_sequence)
        if not order:
            raise ValueError(f"Order {emsx_sequence} not found")

        order.broker = broker
        order.status = "WORKING"

        # Log routing
        self._execution_log.append({
            "type": "order_routed",
            "sequence": emsx_sequence,
            "broker": broker,
            "strategy": strategy,
            "timestamp": datetime.now().isoformat(),
        })

        # Notify
        if self._on_update:
            await self._on_update(order)

        # Simulate async fill
        asyncio.create_task(self._simulate_fill(order))

        return emsx_sequence * 10  # Mock route ID

    async def _simulate_fill(self, order: EMSXOrder) -> None:
        """Simulate order execution with delay."""
        await asyncio.sleep(self._fill_delay)

        # Random fill or reject
        if random.random() < self._fill_prob:
            # Generate a realistic fill price
            fill_price = self._generate_fill_price(order)

            order.status = "FILLED"
            order.filled_amount = order.amount
            order.avg_price = fill_price

            # Create fill notification
            fill = EMSXFill(
                emsx_sequence=order.emsx_sequence,
                fill_id=str(uuid4()),
                filled_amount=order.amount,
                fill_price=fill_price,
                timestamp=datetime.now(),
                venue="MOCK_VENUE",
            )

            # Log fill
            self._execution_log.append({
                "type": "fill",
                "sequence": order.emsx_sequence,
                "amount": order.amount,
                "price": fill_price,
                "timestamp": datetime.now().isoformat(),
            })

            # Notify
            if self._on_fill:
                await self._on_fill(fill)

        else:
            order.status = "REJECTED"

            self._execution_log.append({
                "type": "rejected",
                "sequence": order.emsx_sequence,
                "reason": "Mock rejection",
                "timestamp": datetime.now().isoformat(),
            })

        # Notify order update
        if self._on_update:
            await self._on_update(order)

    def _generate_fill_price(self, order: EMSXOrder) -> float:
        """Generate a realistic fill price based on order type."""
        # If limit order, use limit price with small slippage
        if order.order_type == "LIMIT" and order.limit_price:
            slippage = random.uniform(-0.0002, 0.0002)
            return order.limit_price + slippage

        # For market orders, generate based on typical price for pair
        # These are approximate mid-market prices
        base_prices = {
            "EURUSD": 1.0850,
            "GBPUSD": 1.2650,
            "USDJPY": 149.50,
            "AUDUSD": 0.6550,
            "USDCAD": 1.3550,
            "NZDUSD": 0.6050,
            "USDCHF": 0.8850,
        }

        # Extract pair from ticker (e.g., "EURUSD Curncy" -> "EURUSD")
        pair = order.ticker.split()[0] if " " in order.ticker else order.ticker

        base = base_prices.get(pair, 1.0)

        # Add spread based on side
        spread = 0.0003  # 3 pip spread
        if order.side == "BUY":
            return base + spread / 2
        else:
            return base - spread / 2

    async def cancel_order(self, emsx_sequence: int) -> bool:
        """Cancel an order."""
        if not self._connected:
            raise RuntimeError("Not connected to EMSX")

        order = self._orders.get(emsx_sequence)
        if not order:
            return False

        if order.status in ("FILLED", "CANCELLED"):
            return False

        order.status = "CANCELLED"

        self._execution_log.append({
            "type": "cancelled",
            "sequence": emsx_sequence,
            "timestamp": datetime.now().isoformat(),
        })

        if self._on_update:
            await self._on_update(order)

        return True

    async def subscribe_order_updates(
        self,
        on_update: Callable[[EMSXOrder], Awaitable[None]],
    ) -> None:
        """Subscribe to order updates."""
        self._on_update = on_update

    async def subscribe_fills(
        self,
        on_fill: Callable[[EMSXFill], Awaitable[None]],
    ) -> None:
        """Subscribe to fill notifications."""
        self._on_fill = on_fill

    def get_order(self, emsx_sequence: int) -> Optional[EMSXOrder]:
        """Get an order by sequence number."""
        return self._orders.get(emsx_sequence)

    def get_all_orders(self) -> list[EMSXOrder]:
        """Get all orders."""
        return list(self._orders.values())

    def get_execution_log(self) -> list[dict]:
        """Get the execution log."""
        return self._execution_log.copy()

    def clear(self) -> None:
        """Clear all orders and logs."""
        self._orders.clear()
        self._execution_log.clear()
        self._sequence_counter = 1000


def create_mock_emsx_client(
    fill_delay_seconds: float = 0.5,
    fill_probability: float = 0.95,
) -> MockEMSXClient:
    """Factory function to create a MockEMSXClient."""
    return MockEMSXClient(
        fill_delay_seconds=fill_delay_seconds,
        fill_probability=fill_probability,
    )
