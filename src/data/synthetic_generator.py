"""Synthetic FX trading conversation generator.

Generates realistic trading conversations for testing and training.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from src.orders.models import ChatMessage, CurrencyPair, OrderSide


@dataclass
class ConversationTemplate:
    """Template for a conversation flow."""

    name: str
    messages: list[tuple[str, str]]  # (role, template)
    description: str


class SyntheticDataGenerator:
    """Generates synthetic FX trading conversations."""

    # Currency pair variations with their slang
    PAIR_VARIATIONS = {
        CurrencyPair.GBPUSD: ["cable", "GBPUSD", "GBP/USD", "sterling"],
        CurrencyPair.EURUSD: ["fiber", "fibre", "EURUSD", "EUR/USD", "euro dollar"],
        CurrencyPair.USDJPY: ["dollar yen", "USDJPY", "USD/JPY", "gopher"],
        CurrencyPair.AUDUSD: ["aussie", "AUDUSD", "AUD/USD"],
        CurrencyPair.NZDUSD: ["kiwi", "NZDUSD", "NZD/USD"],
        CurrencyPair.USDCAD: ["loonie", "USDCAD", "USD/CAD", "funds"],
        CurrencyPair.USDCHF: ["swissy", "USDCHF", "USD/CHF"],
        CurrencyPair.EURGBP: ["chunnel", "EURGBP", "EUR/GBP"],
        CurrencyPair.GBPJPY: ["guppy", "GBPJPY", "GBP/JPY", "sterling yen"],
    }

    # Size variations
    SIZE_VARIATIONS = {
        1_000_000_000: ["1 yard", "1 bio", "1bn", "a yard", "1 billion"],
        5_000_000_000: ["5 yards", "5 bio", "5bn", "5 billion"],
        10_000_000_000: ["10 yards", "10 bio", "10bn", "10 billion"],
        50_000_000_000: ["50 yards", "50 bio", "50bn", "50 billion"],
        100_000_000_000: ["100 yards", "100 bio", "100bn", "100 billion"],
        10_000_000: ["10 mio", "10m", "10 million", "10 bucks", "10mm"],
        25_000_000: ["25 mio", "25m", "25 million", "25 bucks", "25mm"],
        50_000_000: ["50 mio", "50m", "50 million", "50 bucks", "50mm"],
        100_000_000: ["100 mio", "100m", "100 million", "100 bucks", "100mm"],
    }

    # Direction variations
    BUY_VARIATIONS = [
        "buy",
        "I'll buy",
        "buying",
        "I'll take",
        "lift the offer",
        "take the offer",
        "I'll pay",
        "yours",
    ]

    SELL_VARIATIONS = [
        "sell",
        "I'll sell",
        "selling",
        "I'll give",
        "hit the bid",
        "mine",
    ]

    # RFQ variations
    RFQ_TEMPLATES = [
        "Can I get a price in {size} {pair}?",
        "Price in {size} {pair}",
        "What's your market in {pair}?",
        "Show me {size} {pair}",
        "Where are you in {pair}?",
        "Need a price in {size} {pair}",
        "Price for {size} {pair} please",
        "What's {pair} for {size}?",
        "{size} {pair} please",
    ]

    # Execution variations
    EXECUTE_TEMPLATES = [
        "Done at {price}",
        "I'll {direction} at {price}",
        "Agreed at {price}",
        "{direction} at {price}",
        "Done",
        "Confirmed",
        "I'll {direction} {size} at {price}",
        "I'll {direction} {size} {pair} at {price}",
    ]

    # Market execution variations
    MARKET_TEMPLATES = [
        "Lift the offer",
        "Hit the bid",
        "Take the offer",
        "Yours",
        "Mine",
        "I'll {direction}",
        "{direction} the {size}",
    ]

    # Cancel variations
    CANCEL_TEMPLATES = [
        "Nothing done",
        "Cancel that",
        "Pass",
        "No thanks",
        "Leave it",
        "N/D",
        "Not interested",
    ]

    def __init__(self, seed: Optional[int] = None):
        """Initialize generator.

        Args:
            seed: Random seed for reproducibility
        """
        if seed is not None:
            random.seed(seed)

        self.conversation_templates = self._build_conversation_templates()

    def _build_conversation_templates(self) -> list[ConversationTemplate]:
        """Build conversation flow templates."""
        return [
            # Simple RFQ → Quote → Execute
            ConversationTemplate(
                name="rfq_execute",
                messages=[
                    ("client", "{rfq}"),
                    ("dealer", "We're {bid}/{ask} in {size}"),
                    ("client", "{execute}"),
                ],
                description="Client requests quote, dealer provides, client executes",
            ),
            # RFQ → Quote → Cancel
            ConversationTemplate(
                name="rfq_cancel",
                messages=[
                    ("client", "{rfq}"),
                    ("dealer", "We're {bid}/{ask}"),
                    ("client", "{cancel}"),
                ],
                description="Client requests quote, dealer provides, client cancels",
            ),
            # Direct execution
            ConversationTemplate(
                name="direct_execute",
                messages=[
                    ("client", "{execute_full}"),
                ],
                description="Client executes directly without RFQ",
            ),
            # Multi-message accumulation
            ConversationTemplate(
                name="accumulation",
                messages=[
                    ("client", "{size} {pair}"),
                    ("dealer", "OK, price coming"),
                    ("dealer", "We're {bid}/{ask}"),
                    ("client", "{execute}"),
                ],
                description="Client builds order across messages",
            ),
            # Price disagreement → amend
            ConversationTemplate(
                name="amend_size",
                messages=[
                    ("client", "Price in {size} {pair}?"),
                    ("dealer", "We're {bid}/{ask}"),
                    ("client", "Actually make that {size2}"),
                    ("dealer", "OK, {bid2}/{ask2} for {size2}"),
                    ("client", "{execute}"),
                ],
                description="Client amends size mid-conversation",
            ),
            # Market order
            ConversationTemplate(
                name="market_order",
                messages=[
                    ("client", "Where are you in {pair}?"),
                    ("dealer", "{bid}/{ask}"),
                    ("client", "{market}"),
                ],
                description="Client executes at market",
            ),
            # Confirmation check
            ConversationTemplate(
                name="confirmation",
                messages=[
                    ("client", "{execute_full}"),
                    ("dealer", "Confirming: {direction} {size} {pair} at {price}"),
                    ("client", "Correct"),
                ],
                description="Post-trade confirmation",
            ),
        ]

    def _random_pair_string(self, pair: Optional[CurrencyPair] = None) -> tuple[CurrencyPair, str]:
        """Get random pair and its string representation.

        Args:
            pair: Specific pair to use, or random if None

        Returns:
            Tuple of (pair, string)
        """
        if pair is None:
            pair = random.choice(list(self.PAIR_VARIATIONS.keys()))

        pair_str = random.choice(self.PAIR_VARIATIONS[pair])
        return pair, pair_str

    def _random_size_string(self, size: Optional[float] = None) -> tuple[float, str]:
        """Get random size and its string representation.

        Args:
            size: Specific size to use, or random if None

        Returns:
            Tuple of (size, string)
        """
        if size is None:
            size = random.choice(list(self.SIZE_VARIATIONS.keys()))

        size_str = random.choice(self.SIZE_VARIATIONS[size])
        return size, size_str

    def _random_direction_string(self, side: Optional[OrderSide] = None) -> tuple[OrderSide, str]:
        """Get random direction and its string representation.

        Args:
            side: Specific side to use, or random if None

        Returns:
            Tuple of (side, string)
        """
        if side is None:
            side = random.choice([OrderSide.BUY, OrderSide.SELL])

        if side == OrderSide.BUY:
            side_str = random.choice(self.BUY_VARIATIONS)
        else:
            side_str = random.choice(self.SELL_VARIATIONS)

        return side, side_str

    def _random_price(self, pair: CurrencyPair) -> float:
        """Generate random price for pair.

        Args:
            pair: Currency pair

        Returns:
            Random price
        """
        # Rough price ranges for realism
        price_ranges = {
            CurrencyPair.EURUSD: (1.05, 1.15),
            CurrencyPair.GBPUSD: (1.20, 1.35),
            CurrencyPair.USDJPY: (140.0, 155.0),
            CurrencyPair.AUDUSD: (0.60, 0.70),
            CurrencyPair.NZDUSD: (0.55, 0.65),
            CurrencyPair.USDCAD: (1.30, 1.40),
            CurrencyPair.USDCHF: (0.85, 0.95),
            CurrencyPair.EURGBP: (0.85, 0.90),
            CurrencyPair.GBPJPY: (180.0, 200.0),
        }

        min_price, max_price = price_ranges.get(pair, (1.0, 2.0))
        return round(random.uniform(min_price, max_price), 4)

    def generate_conversation(
        self,
        template_name: Optional[str] = None,
        pair: Optional[CurrencyPair] = None,
        size: Optional[float] = None,
        side: Optional[OrderSide] = None,
    ) -> list[ChatMessage]:
        """Generate a synthetic conversation.

        Args:
            template_name: Specific template to use, or random if None
            pair: Currency pair to use
            size: Trade size to use
            side: Trade direction to use

        Returns:
            List of chat messages
        """
        # Select template
        if template_name:
            template = next(t for t in self.conversation_templates if t.name == template_name)
        else:
            template = random.choice(self.conversation_templates)

        # Generate parameters
        pair, pair_str = self._random_pair_string(pair)
        size, size_str = self._random_size_string(size)
        size2, size2_str = self._random_size_string()
        side, direction_str = self._random_direction_string(side)

        # Generate prices
        mid_price = self._random_price(pair)
        spread = random.uniform(0.0005, 0.0020)  # 0.5-2 pips
        bid = round(mid_price - spread / 2, 4)
        ask = round(mid_price + spread / 2, 4)

        # Second set of prices for amendments
        mid_price2 = self._random_price(pair)
        bid2 = round(mid_price2 - spread / 2, 4)
        ask2 = round(mid_price2 + spread / 2, 4)

        # Execution price (client picks bid or ask)
        exec_price = ask if side == OrderSide.BUY else bid

        # Build template variables
        vars_dict = {
            "pair": pair_str,
            "size": size_str,
            "size2": size2_str,
            "direction": direction_str,
            "bid": bid,
            "ask": ask,
            "bid2": bid2,
            "ask2": ask2,
            "price": exec_price,
            "rfq": random.choice(self.RFQ_TEMPLATES).format(size=size_str, pair=pair_str),
            "execute": random.choice(self.EXECUTE_TEMPLATES[:5]).format(
                price=exec_price,
                direction=direction_str,
                size=size_str,
                pair=pair_str,
            ),
            "execute_full": random.choice(self.EXECUTE_TEMPLATES[5:]).format(
                direction=direction_str,
                size=size_str,
                pair=pair_str,
                price=exec_price,
            ),
            "market": random.choice(self.MARKET_TEMPLATES).format(
                direction=direction_str,
                size=size_str,
            ),
            "cancel": random.choice(self.CANCEL_TEMPLATES),
        }

        # Generate messages
        messages = []
        base_time = datetime(2024, 1, 1, 10, 0, 0)

        for i, (role, msg_template) in enumerate(template.messages):
            text = msg_template.format(**vars_dict)
            messages.append(
                ChatMessage(
                    content=text,
                    sender=f"Client_{pair.value}" if role == "client" else "Dealer",
                    timestamp=base_time + timedelta(seconds=i * 10),
                    conversation_id=f"conv_{template.name}_{pair.value}",
                    is_from_client=(role == "client"),
                )
            )

        return messages

    def generate_dataset(
        self,
        num_conversations: int,
        include_all_pairs: bool = True,
        include_all_templates: bool = True,
    ) -> list[list[ChatMessage]]:
        """Generate a dataset of conversations.

        Args:
            num_conversations: Number of conversations to generate
            include_all_pairs: Ensure all currency pairs appear at least once
            include_all_templates: Ensure all templates appear at least once

        Returns:
            List of conversations (each is a list of messages)
        """
        conversations = []

        # First ensure coverage
        if include_all_pairs:
            for pair in self.PAIR_VARIATIONS.keys():
                conv = self.generate_conversation(pair=pair)
                conversations.append(conv)

        if include_all_templates:
            for template in self.conversation_templates:
                conv = self.generate_conversation(template_name=template.name)
                conversations.append(conv)

        # Fill remaining with random
        while len(conversations) < num_conversations:
            conv = self.generate_conversation()
            conversations.append(conv)

        # Shuffle
        random.shuffle(conversations)

        return conversations[:num_conversations]


def create_generator(seed: Optional[int] = None) -> SyntheticDataGenerator:
    """Factory function to create a generator.

    Args:
        seed: Random seed for reproducibility

    Returns:
        Configured generator
    """
    return SyntheticDataGenerator(seed=seed)
