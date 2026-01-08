"""Mock Bloomberg IB client for development and testing."""

import asyncio
import random
from datetime import datetime
from typing import Awaitable, Callable, Optional
from uuid import uuid4

from src.bloomberg.interfaces import IBClientInterface, IBMessage


class MockIBClient(IBClientInterface):
    """Mock implementation of Bloomberg IB chat client.

    Simulates incoming client messages for development and testing.
    """

    def __init__(self):
        """Initialize mock client."""
        self._connected = False
        self._subscriptions: dict[str, Callable[[IBMessage], Awaitable[None]]] = {}
        self._message_history: list[IBMessage] = []
        self._running = False

    async def connect(self) -> None:
        """Simulate connection to Bloomberg IB."""
        await asyncio.sleep(0.1)  # Simulate connection delay
        self._connected = True

    async def disconnect(self) -> None:
        """Simulate disconnection."""
        self._connected = False
        self._running = False

    async def subscribe_to_room(
        self,
        room_id: str,
        on_message: Callable[[IBMessage], Awaitable[None]],
    ) -> None:
        """Subscribe to messages in a chat room."""
        if not self._connected:
            raise RuntimeError("Not connected to IB")

        self._subscriptions[room_id] = on_message

    async def send_message(
        self,
        conversation_id: str,
        content: str,
    ) -> None:
        """Send a message (log it for mock)."""
        if not self._connected:
            raise RuntimeError("Not connected to IB")

        # In mock, just log the outgoing message
        message = IBMessage(
            message_id=str(uuid4()),
            conversation_id=conversation_id,
            sender_uuid="trader_bot",
            sender_name="TraderBot",
            sender_firm="OurFirm",
            content=content,
            timestamp=datetime.now(),
        )
        self._message_history.append(message)

    async def inject_message(
        self,
        conversation_id: str,
        content: str,
        sender_name: str = "ClientA",
        sender_firm: str = "HedgeFundX",
    ) -> IBMessage:
        """Inject a simulated client message.

        Use this in tests or demos to simulate incoming messages.

        Args:
            conversation_id: Conversation to inject into
            content: Message content
            sender_name: Sender name
            sender_firm: Sender firm

        Returns:
            The injected message
        """
        message = IBMessage(
            message_id=str(uuid4()),
            conversation_id=conversation_id,
            sender_uuid=f"client_{sender_name.lower().replace(' ', '_')}",
            sender_name=sender_name,
            sender_firm=sender_firm,
            content=content,
            timestamp=datetime.now(),
        )

        self._message_history.append(message)

        # Notify subscribers
        for room_id, callback in self._subscriptions.items():
            if room_id == conversation_id or room_id == "*":
                await callback(message)

        return message

    async def run_demo_scenario(
        self,
        conversation_id: str,
        scenario: str = "rfq_execute",
    ) -> None:
        """Run a demo conversation scenario.

        Args:
            conversation_id: Conversation ID to use
            scenario: Scenario type (rfq_execute, rfq_cancel, rfq_amend)
        """
        scenarios = {
            "rfq_execute": [
                ("ClientA", "HedgeFundX", "Can I get a price in 50 yards cable?"),
                # (Trader would quote here)
                ("ClientA", "HedgeFundX", "Done at 85. I'll take it."),
            ],
            "rfq_cancel": [
                ("ClientA", "HedgeFundX", "Price in 25 mio euro dollar please"),
                # (Trader would quote here)
                ("ClientA", "HedgeFundX", "Nothing done, thanks"),
            ],
            "rfq_amend": [
                ("ClientA", "HedgeFundX", "Need a price in 100 mio aussie"),
                # (Trader would quote here)
                ("ClientA", "HedgeFundX", "Actually make it 50 mio"),
                ("ClientA", "HedgeFundX", "Lift the offer"),
            ],
            "direct_execution": [
                ("ClientB", "MacroFund", "I'll pay for 25 yards fiber at market"),
            ],
            "slang_heavy": [
                ("ClientC", "RealMoneyAcc", "whats your mkt in 2 yards of cable"),
                # (Trader would quote here)
                ("ClientC", "RealMoneyAcc", "mine at the bid"),
            ],
        }

        messages = scenarios.get(scenario, scenarios["rfq_execute"])

        for sender_name, sender_firm, content in messages:
            await self.inject_message(
                conversation_id=conversation_id,
                content=content,
                sender_name=sender_name,
                sender_firm=sender_firm,
            )
            # Small delay between messages
            await asyncio.sleep(0.5)

    def get_message_history(self) -> list[IBMessage]:
        """Get all message history."""
        return self._message_history.copy()

    def clear_history(self) -> None:
        """Clear message history."""
        self._message_history.clear()


def create_mock_ib_client() -> MockIBClient:
    """Factory function to create a MockIBClient."""
    return MockIBClient()
