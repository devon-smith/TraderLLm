"""Entity extraction from FX trading messages."""

import re
from typing import Optional

from src.nlp.fx_lexicon import FXLexicon
from src.orders.models import CurrencyPair, FXTradeEntities, OrderSide


class EntityExtractor:
    """Extracts trading entities from messages using rule-based patterns."""

    def __init__(self, lexicon: Optional[FXLexicon] = None):
        """Initialize extractor with lexicon.

        Args:
            lexicon: FX lexicon for normalization. Creates default if None.
        """
        self.lexicon = lexicon or FXLexicon()

    def extract(
        self,
        text: str,
        context: Optional[FXTradeEntities] = None,
    ) -> FXTradeEntities:
        """Extract all trading entities from a message.

        Args:
            text: Message text to parse
            context: Previous entities from conversation for co-reference

        Returns:
            FXTradeEntities with all extracted fields
        """
        entities = FXTradeEntities()

        # Extract each entity type
        pair, pair_conf = self._extract_currency_pair(text)
        if pair:
            entities.currency_pair = pair
            entities.pair_confidence = pair_conf

        # Extract price(s) BEFORE amount to detect price context
        quote = self.lexicon.parse_two_way_quote(text)
        if quote:
            entities.bid_price = quote.bid
            entities.ask_price = quote.ask
            entities.price_confidence = 0.9
        else:
            price = self.lexicon.parse_single_price(text)
            if price:
                # If price looks like shorthand (e.g., 85), try to reconstruct using context
                if price < 10 and context and (context.bid_price or context.ask_price):
                    # Choose reference side by cues in text
                    text_lower = text.lower()
                    ref = None
                    if any(k in text_lower for k in ["paid", "lift", "take"]):
                        ref = context.ask_price or context.bid_price
                    elif any(k in text_lower for k in ["given", "hit"]):
                        ref = context.bid_price or context.ask_price
                    else:
                        # Fallback: prefer whichever side exists
                        ref = context.ask_price or context.bid_price

                    reconstructed = self.lexicon.reconstruct_price(
                        shorthand=price,
                        pair=context.currency_pair or entities.currency_pair,
                        reference_price=ref,
                    )
                    if reconstructed:
                        entities.price = reconstructed
                        entities.price_confidence = 0.85
                    else:
                        entities.price = price
                        entities.price_confidence = 0.8
                else:
                    entities.price = price
                    entities.price_confidence = 0.8

        # Extract amount
        amount, amount_conf = self._extract_amount(text, extracted_price=entities.price)
        if amount:
            entities.amount = amount
            entities.amount_confidence = amount_conf

        side, side_conf = self._extract_side(text)
        if side:
            entities.side = side
            entities.side_confidence = side_conf

        # Apply context for missing fields (co-reference resolution)
        if context:
            entities = self._apply_context(entities, context)

        return entities

    def _extract_currency_pair(self, text: str) -> tuple[Optional[CurrencyPair], float]:
        """Extract currency pair from text.

        Returns:
            Tuple of (CurrencyPair or None, confidence)
        """
        pair = self.lexicon.normalize_pair(text)
        if pair:
            # Higher confidence for explicit codes, lower for slang
            text_lower = text.lower()
            if pair.value.lower() in text_lower or "/" in text_lower:
                return pair, 0.95
            else:
                return pair, 0.85

        return None, 0.0

    def _extract_amount(self, text: str, extracted_price: Optional[float] = None) -> tuple[Optional[float], float]:
        """Extract trade amount from text.

        Args:
            text: Text to extract from
            extracted_price: If a price was already extracted, avoid treating it as amount

        Returns:
            Tuple of (amount or None, confidence)
        """
        amount = self.lexicon.parse_size(text)
        if amount:
            # If this looks like the same number we extracted as price, skip it
            if extracted_price and abs(amount - extracted_price * 1_000_000) < 1:
                # The "amount" is just the price defaulted to millions
                return None, 0.0

            # Validate reasonable size for FX
            if 1_000 <= amount <= 100_000_000_000:  # 1K to 100B
                return amount, 0.9
            elif amount < 1_000:
                # Might be lots or a typo
                return amount * 100_000, 0.6  # Assume standard lots
            else:
                # Extremely large (>100B) - possible but rare
                return amount, 0.7

        return None, 0.0

    def _extract_side(self, text: str) -> tuple[Optional[OrderSide], float]:
        """Extract trade direction from text.

        Returns:
            Tuple of (OrderSide or None, confidence)
        """
        side, confidence = self.lexicon.parse_direction(text)

        # Boost confidence for very explicit signals
        text_lower = text.lower()
        explicit_buy = any(s in text_lower for s in ["i'll buy", "i buy", "buying", "i'm a buyer"])
        explicit_sell = any(s in text_lower for s in ["i'll sell", "i sell", "selling", "i'm a seller"])

        if explicit_buy and not explicit_sell:
            return OrderSide.BUY, 0.95
        elif explicit_sell and not explicit_buy:
            return OrderSide.SELL, 0.95

        return side, confidence

    def _apply_context(
        self,
        entities: FXTradeEntities,
        context: FXTradeEntities,
    ) -> FXTradeEntities:
        """Fill missing fields from conversation context.

        Applies lower confidence to context-derived fields.
        """
        # Currency pair from context
        if entities.currency_pair is None and context.currency_pair:
            entities.currency_pair = context.currency_pair
            entities.pair_confidence = context.pair_confidence * 0.8

        # Amount from context
        if entities.amount is None and context.amount:
            entities.amount = context.amount
            entities.amount_confidence = context.amount_confidence * 0.7

        # Side is NOT inherited from context - must be explicit
        # This prevents dangerous misattribution

        # Prices from context (for quote reference)
        if entities.bid_price is None and context.bid_price:
            entities.bid_price = context.bid_price
        if entities.ask_price is None and context.ask_price:
            entities.ask_price = context.ask_price

        return entities

    def infer_side_from_price(
        self,
        text: str,
        entities: FXTradeEntities,
    ) -> tuple[Optional[OrderSide], float]:
        """Infer trade direction by matching execution price to bid/ask.

        If client says "done at 85" and our ask was 85, they're buying.

        Args:
            text: Message text (for additional context)
            entities: Entities with bid/ask from context

        Returns:
            Tuple of (OrderSide or None, confidence)
        """
        if entities.price is None:
            return None, 0.0

        if entities.bid_price is None or entities.ask_price is None:
            return None, 0.0

        price = entities.price
        bid = entities.bid_price
        ask = entities.ask_price

        # Check which side price matches
        bid_diff = abs(price - bid)
        ask_diff = abs(price - ask)

        # If price matches ask, client is buying (lifting the offer)
        if ask_diff < bid_diff and ask_diff < 0.5:  # Within 0.5 pip tolerance
            return OrderSide.BUY, 0.85

        # If price matches bid, client is selling (hitting the bid)
        if bid_diff < ask_diff and bid_diff < 0.5:
            return OrderSide.SELL, 0.85

        return None, 0.0

    def extract_with_side_inference(
        self,
        text: str,
        context: Optional[FXTradeEntities] = None,
    ) -> FXTradeEntities:
        """Extract entities and infer side from price if not explicit.

        This is the main entry point when processing execution messages.
        """
        entities = self.extract(text, context)

        # If no explicit side but we have price and quote, try to infer
        if entities.side is None and entities.price:
            inferred_side, confidence = self.infer_side_from_price(text, entities)
            if inferred_side:
                entities.side = inferred_side
                entities.side_confidence = confidence

        # Check for market order direction from keywords
        if entities.side is None:
            text_lower = text.lower().strip()
            # Standalone words first (exact match)
            if text_lower == "yours":
                entities.side = OrderSide.BUY
                entities.side_confidence = 0.9
            elif text_lower == "mine":
                entities.side = OrderSide.SELL
                entities.side_confidence = 0.9
            # Then check phrases
            elif "lift" in text_lower or "take the offer" in text_lower:
                entities.side = OrderSide.BUY
                entities.side_confidence = 0.9
            elif "hit" in text_lower or "hit the bid" in text_lower:
                entities.side = OrderSide.SELL
                entities.side_confidence = 0.9

        return entities


def create_extractor() -> EntityExtractor:
    """Factory function to create a configured EntityExtractor."""
    return EntityExtractor(FXLexicon())
