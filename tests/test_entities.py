"""Tests for entity extraction."""

import pytest

from src.nlp.entities import EntityExtractor
from src.nlp.fx_lexicon import FXLexicon
from src.orders.models import CurrencyPair, FXTradeEntities, OrderSide


class TestEntityExtractor:
    """Test cases for EntityExtractor."""

    @pytest.fixture
    def extractor(self):
        """Create extractor instance."""
        return EntityExtractor(FXLexicon())

    # =========================================================================
    # Basic Entity Extraction
    # =========================================================================

    def test_extract_rfq_with_slang(self, extractor):
        """Test extraction from RFQ with slang."""
        result = extractor.extract("Can I get a price in 50 yards cable?")

        assert result.currency_pair == CurrencyPair.GBPUSD
        assert result.amount == 50_000_000_000
        assert result.pair_confidence > 0.8
        assert result.amount_confidence > 0.8

    def test_extract_rfq_with_standard_codes(self, extractor):
        """Test extraction with standard currency codes."""
        result = extractor.extract("Price for 25 mio EUR/USD")

        assert result.currency_pair == CurrencyPair.EURUSD
        assert result.amount == 25_000_000

    def test_extract_execution_with_direction(self, extractor):
        """Test extraction from execution message."""
        result = extractor.extract("Done at 1.2585. I'll buy it.")

        assert result.side == OrderSide.BUY
        assert result.price == 1.2585
        assert result.side_confidence > 0.8

    def test_extract_sell_direction(self, extractor):
        """Test sell direction extraction."""
        result = extractor.extract("I'll sell 50 mio fiber")

        assert result.currency_pair == CurrencyPair.EURUSD
        assert result.amount == 50_000_000
        assert result.side == OrderSide.SELL

    # =========================================================================
    # Context Application
    # =========================================================================

    def test_apply_context_for_pair(self, extractor):
        """Test that context fills in missing pair."""
        context = FXTradeEntities(
            currency_pair=CurrencyPair.GBPUSD,
            amount=50_000_000_000,
            pair_confidence=0.9,
            amount_confidence=0.9,
        )

        result = extractor.extract("Done at 85", context)

        # Should inherit pair from context
        assert result.currency_pair == CurrencyPair.GBPUSD
        assert result.pair_confidence < 0.9  # Lower confidence for inherited

    def test_context_does_not_override_explicit(self, extractor):
        """Test that explicit entities override context."""
        context = FXTradeEntities(
            currency_pair=CurrencyPair.GBPUSD,
            pair_confidence=0.9,
        )

        result = extractor.extract("Price in fiber please", context)

        # Explicit fiber should override cable from context
        assert result.currency_pair == CurrencyPair.EURUSD

    def test_side_not_inherited(self, extractor):
        """Test that side is NOT inherited from context (safety)."""
        context = FXTradeEntities(
            currency_pair=CurrencyPair.GBPUSD,
            side=OrderSide.BUY,
            side_confidence=0.9,
        )

        result = extractor.extract("Done at 85", context)

        # Side should NOT be inherited - must be explicit
        assert result.side is None

    # =========================================================================
    # Side Inference from Price
    # =========================================================================

    def test_infer_side_from_ask(self, extractor):
        """Test inferring buy from matching ask price."""
        entities = FXTradeEntities(
            currency_pair=CurrencyPair.GBPUSD,
            price=90,
            bid_price=85,
            ask_price=90,
        )

        side, conf = extractor.infer_side_from_price("done at 90", entities)

        assert side == OrderSide.BUY
        assert conf > 0.8

    def test_infer_side_from_bid(self, extractor):
        """Test inferring sell from matching bid price."""
        entities = FXTradeEntities(
            currency_pair=CurrencyPair.GBPUSD,
            price=85,
            bid_price=85,
            ask_price=90,
        )

        side, conf = extractor.infer_side_from_price("done at 85", entities)

        assert side == OrderSide.SELL
        assert conf > 0.8

    # =========================================================================
    # Extract with Side Inference
    # =========================================================================

    def test_extract_with_lift_inference(self, extractor):
        """Test that 'lift' implies buy."""
        result = extractor.extract_with_side_inference("lift the offer")

        assert result.side == OrderSide.BUY
        assert result.side_confidence > 0.8

    def test_extract_with_hit_inference(self, extractor):
        """Test that 'hit' implies sell."""
        result = extractor.extract_with_side_inference("hit the bid")

        assert result.side == OrderSide.SELL
        assert result.side_confidence > 0.8

    # =========================================================================
    # Entity Completeness
    # =========================================================================

    def test_is_complete_for_rfq(self, extractor):
        """Test RFQ completeness check."""
        result = extractor.extract("50 yards cable")

        assert result.is_complete_for_rfq
        assert not result.is_complete_for_execution  # Missing side

    def test_is_complete_for_execution(self, extractor):
        """Test execution completeness check."""
        result = extractor.extract("I'll buy 50 yards cable")

        assert result.is_complete_for_rfq
        assert result.is_complete_for_execution

    def test_missing_fields(self, extractor):
        """Test missing fields detection."""
        result = extractor.extract("price please")

        assert "currency_pair" in result.missing_fields
        assert "amount" in result.missing_fields
        assert "side" in result.missing_fields
