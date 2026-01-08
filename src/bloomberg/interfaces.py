"""Abstract interfaces for Bloomberg integration.

These interfaces define the contract for Bloomberg API integration.
Concrete implementations can be:
- MockIBClient / MockEMSXClient for development/testing
- Real Bloomberg clients when API access is available
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Awaitable, Callable, Optional


@dataclass
class IBMessage:
    """Incoming Bloomberg IB chat message."""

    message_id: str
    conversation_id: str
    sender_uuid: str
    sender_name: str
    sender_firm: str
    content: str
    timestamp: datetime


@dataclass
class EMSXOrder:
    """EMSX order representation."""

    # Identifiers
    emsx_sequence: int
    client_order_id: str

    # Order details
    ticker: str           # Currency pair like "EURUSD Curncy"
    side: str             # "BUY" or "SELL"
    amount: float
    order_type: str       # "MARKET" or "LIMIT"
    limit_price: Optional[float] = None

    # Status
    status: str = "NEW"   # NEW, WORKING, FILLED, CANCELLED, REJECTED
    filled_amount: float = 0.0
    avg_price: Optional[float] = None

    # Routing
    broker: str = ""
    account: str = ""


@dataclass
class EMSXFill:
    """EMSX fill/execution notification."""

    emsx_sequence: int
    fill_id: str
    filled_amount: float
    fill_price: float
    timestamp: datetime
    venue: str


class IBClientInterface(ABC):
    """Abstract interface for Bloomberg IB chat client."""

    @abstractmethod
    async def connect(self) -> None:
        """Establish connection to Bloomberg IB."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from Bloomberg IB."""
        pass

    @abstractmethod
    async def subscribe_to_room(
        self,
        room_id: str,
        on_message: Callable[[IBMessage], Awaitable[None]],
    ) -> None:
        """Subscribe to messages in a chat room.

        Args:
            room_id: Bloomberg chat room identifier
            on_message: Async callback for incoming messages
        """
        pass

    @abstractmethod
    async def send_message(
        self,
        conversation_id: str,
        content: str,
    ) -> None:
        """Send a message to a conversation.

        Args:
            conversation_id: Target conversation
            content: Message content
        """
        pass


class EMSXClientInterface(ABC):
    """Abstract interface for Bloomberg EMSX client."""

    @abstractmethod
    async def connect(self) -> None:
        """Connect to EMSX service."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from EMSX service."""
        pass

    @abstractmethod
    async def create_order(self, order: EMSXOrder) -> int:
        """Create a new order in EMSX.

        Args:
            order: Order details

        Returns:
            EMSX sequence number
        """
        pass

    @abstractmethod
    async def route_order(
        self,
        emsx_sequence: int,
        broker: str,
        strategy: Optional[str] = None,
    ) -> int:
        """Route an order to a broker.

        Args:
            emsx_sequence: EMSX sequence number
            broker: Broker identifier
            strategy: Optional algo strategy

        Returns:
            Route ID
        """
        pass

    @abstractmethod
    async def cancel_order(self, emsx_sequence: int) -> bool:
        """Cancel an order.

        Args:
            emsx_sequence: EMSX sequence number

        Returns:
            True if cancellation accepted
        """
        pass

    @abstractmethod
    async def subscribe_order_updates(
        self,
        on_update: Callable[[EMSXOrder], Awaitable[None]],
    ) -> None:
        """Subscribe to real-time order updates.

        Args:
            on_update: Async callback for order updates
        """
        pass

    @abstractmethod
    async def subscribe_fills(
        self,
        on_fill: Callable[[EMSXFill], Awaitable[None]],
    ) -> None:
        """Subscribe to fill notifications.

        Args:
            on_fill: Async callback for fills
        """
        pass
